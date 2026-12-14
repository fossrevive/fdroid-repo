"""Build signed FOSSRevive F-Droid repo + 1-tap F-Droid & Obtainium Setup Page."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fdroid_catalog as cat

STABLE_SEMVER_RE = re.compile(r"^v([1-9]\d*)\.\d+\.\d+$")
EPHEMERAL_DEV_RE = re.compile(r"^dev-\d{8}-\d{4}$", re.IGNORECASE)


def gh_get_json(url: str, token: str) -> object:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "fossrevive-fdroid-builder"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def select_release(rels: list[dict], prefer_beta: bool) -> dict | None:
    valid = [
        r for r in rels
        if not r.get("draft") and any(str(a.get("name", "")).endswith(".apk") for a in (r.get("assets") or []))
    ]
    if not valid:
        return None
    if prefer_beta:
        for r in valid:
            t = str(r.get("tag_name") or "")
            if r.get("prerelease") is False and STABLE_SEMVER_RE.match(t):
                return r
        for r in valid:
            t = str(r.get("tag_name") or "").lower()
            if "-beta" in t and not EPHEMERAL_DEV_RE.match(t):
                return r
        for r in valid:
            if not EPHEMERAL_DEV_RE.match(str(r.get("tag_name") or "")):
                return r
    return valid[0]


def inspect_apk_package(apk_path: pathlib.Path, fallback_pkg: str) -> tuple[str, list[str]]:
    """Return (exact packageName, sorted application-icon paths) from aapt dump badging."""
    try:
        out = subprocess.check_output(["aapt", "dump", "badging", str(apk_path)], text=True, encoding="utf-8", errors="replace")
    except Exception:
        return fallback_pkg, []
    m_pkg = re.search(r"package:\s+name='([^']+)'", out)
    pkg = m_pkg.group(1).strip() if m_pkg else fallback_pkg
    icons = sorted(
        [(int(m.group(1)), m.group(2)) for m in re.finditer(r"application-icon-(\d+):'([^']+)'", out)],
        key=lambda t: t[0],
        reverse=True,
    )
    return pkg, [p for _, p in icons]


def fetch_obtainium_pack() -> tuple[str, str]:
    try:
        req = urllib.request.Request(cat.OBTAINIUM_RAW_URL, headers={"User-Agent": "fossrevive-fdroid-builder"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw_txt = resp.read().decode("utf-8", errors="replace")
        obj = json.loads(raw_txt)
        apps_arr = obj.get("apps") if isinstance(obj, dict) else []
        if isinstance(apps_arr, list) and apps_arr:
            compact = json.dumps(apps_arr, separators=(",", ":"))
            return raw_txt, "obtainium://apps/" + urllib.parse.quote(compact, safe="")
    except Exception as exc:
        print(f"WARN: failed fetching obtainium pack: {exc!r}", flush=True)
    return '{"apps":[]}\n', "obtainium://add/https://github.com/fossrevive/madhumangal"


def verify_index_v2(index_path: pathlib.Path, expected_count: int) -> None:
    data = json.loads(index_path.read_text(encoding="utf-8"))
    pkgs = data.get("packages") or {}
    print(f"INDEX_V2_PACKAGES_COUNT={len(pkgs)} KEYS={sorted(pkgs.keys())}", flush=True)
    if len(pkgs) != expected_count:
        raise RuntimeError(f"Expected {expected_count} packages in index-v2.json, found {len(pkgs)}: {sorted(pkgs.keys())}")
    for pid, entry in sorted(pkgs.items()):
        md = entry.get("metadata") or {}
        has_icon = bool(md.get("icon"))
        has_cats = bool(md.get("categories"))
        has_desc = bool(md.get("description"))
        has_sum = bool(md.get("summary"))
        print(f"INDEX_V2_APP[{pid}]: icon={has_icon} cats={md.get('categories')} sum={has_sum} desc={has_desc}", flush=True)
        if not (has_icon and has_cats and has_desc and has_sum):
            raise RuntimeError(f"Incomplete index-v2 metadata for {pid}: icon={has_icon} cats={has_cats} sum={has_sum} desc={has_desc}")


def main() -> int:
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    ks_b64 = os.environ.get("FDROID_KEYSTORE_B64", "").strip()
    ks_pass = os.environ.get("FDROID_KEYSTORE_PASS", "").strip()
    ks_alias = os.environ.get("FDROID_KEY_ALIAS", "fossrevive-fdroid").strip()
    if not ks_b64 or not ks_pass:
        print("ERROR: missing FDROID_KEYSTORE_B64 or FDROID_KEYSTORE_PASS", flush=True)
        return 1

    runner_tmp = pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp"))
    ks_path = runner_tmp / "fossrevive-fdroid-repo.p12"
    ks_path.write_bytes(base64.b64decode(ks_b64))
    os.chmod(ks_path, 0o600)

    kt_out = subprocess.check_output(
        ["keytool", "-list", "-v", "-keystore", str(ks_path), "-storepass", ks_pass, "-alias", ks_alias],
        text=True, encoding="utf-8", errors="replace",
    )
    m_fp = re.search(r"SHA256:\s*([0-9A-Fa-f:]+)", kt_out)
    if not m_fp:
        print("ERROR: could not parse SHA256 fingerprint", flush=True)
        return 1
    fp_hex = m_fp.group(1).replace(":", "").upper()
    fp_spaced = " ".join(fp_hex[i : i + 4] for i in range(0, len(fp_hex), 4))
    print(f"FDROID_REPO_FINGERPRINT={fp_hex}", flush=True)

    work_dir = runner_tmp / "fdroid_site"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    repo_dir = work_dir / "repo"
    meta_dir = work_dir / "metadata"
    repo_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)

    downloaded: list[dict] = []
    for app in cat.APPS_CFG:
        slug = app["slug"]
        rels = gh_get_json(f"https://api.github.com/repos/{slug}/releases?per_page=15", tok)
        if not isinstance(rels, list):
            continue
        target_rel = select_release(rels, prefer_beta=bool(app["prefer_beta"]))
        if not target_rel:
            print(f"WARN: no APK release found for {slug}", flush=True)
            continue
        tag = str(target_rel.get("tag_name") or app["fallback_tag"])
        apks = [a for a in (target_rel.get("assets") or []) if str(a.get("name", "")).endswith(".apk")]
        first_apk_path: pathlib.Path | None = None
        for a in apks:
            aname = str(a["name"])
            dest = repo_dir / aname
            req = urllib.request.Request(str(a["browser_download_url"]), headers={"User-Agent": "fossrevive-fdroid-builder"})
            with urllib.request.urlopen(req, timeout=180) as dl:
                dest.write_bytes(dl.read())
            if first_apk_path is None:
                first_apk_path = dest
            print(f"FETCHED[{slug}@{tag}]: {aname} ({dest.stat().st_size} B)", flush=True)
        if first_apk_path is None:
            continue
        actual_pkg, aapt_icons = inspect_apk_package(first_apk_path, app["fallback_pkg"])
        icon_src = cat.write_app_metadata(meta_dir, actual_pkg, app, first_apk_path, aapt_icons)
        print(f"META[{slug}]: pkg={actual_pkg} icon_src={icon_src} cats={app['categories']}", flush=True)
        downloaded.append({
            "slug": slug, "name": app["name"], "pkg_id": actual_pkg,
            "tag": tag, "summary": app["summary"], "apk_count": len(apks),
        })

    if not downloaded:
        print("ERROR: zero APKs downloaded", flush=True)
        return 1

    # Save repo icon OUTSIDE repo/ so fdroid update never indexes it as a 7th phantom app!
    cat.make_badge_icon_png("FR", (28, 126, 214), work_dir / "fdroid-icon.png")

    cfg_file = work_dir / "config.yml"
    cfg_file.write_text(
        f"repo_url: {cat.REPO_URL}\n"
        "repo_name: FOSSRevive Official Repo\n"
        "repo_description: Offline-first, zero-telemetry open-source Android ecosystem.\n"
        "repo_icon: fdroid-icon.png\n"
        "archive_older: 0\n"
        f"keystore: {ks_path}\n"
        f"repo_keyalias: {ks_alias}\n"
        f"keystorepass: {ks_pass}\n"
        f"keypass: {ks_pass}\n"
        "keydname: CN=FOSSRevive, OU=Android, O=FOSSRevive, C=IN\n",
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)

    try:
        subprocess.check_call(["fdroid", "update", "--create-metadata", "--use-date-from-apk", "--pretty"], cwd=str(work_dir))
    finally:
        cfg_file.unlink(missing_ok=True)

    verify_index_v2(repo_dir / "index-v2.json", expected_count=len(downloaded))

    add_uri = f"fdroidrepos://fossrevive.github.io/fdroid-repo/repo?fingerprint={fp_hex}"
    import qrcode
    qrcode.make(add_uri).save(work_dir / "fdroid-qr.png")

    obtainium_raw, obtainium_deep_uri = fetch_obtainium_pack()
    index_html = cat.render_index_html(add_uri, fp_spaced, downloaded, obtainium_deep_uri)

    pub_dir = runner_tmp / "gh_pages_out"
    if pub_dir.exists():
        shutil.rmtree(pub_dir)
    pub_dir.mkdir(parents=True)
    (pub_dir / "index.html").write_text(index_html, encoding="utf-8")
    (pub_dir / ".nojekyll").write_text("", encoding="utf-8")
    (pub_dir / "fossrevive-obtainium.json").write_text(obtainium_raw, encoding="utf-8")
    shutil.copy2(work_dir / "fdroid-qr.png", pub_dir / "fdroid-qr.png")
    shutil.copytree(repo_dir, pub_dir / "repo")
    (pub_dir / "repo-info.json").write_text(
        json.dumps({"repo_url": cat.REPO_URL, "fingerprint": fp_hex, "add_uri": add_uri, "apps_count": len(downloaded)}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"FDROID_BUILD_OK=1 APPS={len(downloaded)} FP={fp_hex}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
