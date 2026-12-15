"""Build signed dual-channel (/repo & /dev/repo) FOSSRevive F-Droid repos with multi-version history."""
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
CANONICAL_PKG_PREFIX = "io.github.fossrevive."


def _dump_yaml(obj: dict) -> str:
    try:
        import yaml
        return yaml.safe_dump(obj, sort_keys=False, allow_unicode=True)
    except Exception:
        lines: list[str] = []
        for k, v in obj.items():
            s = str(v).replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'{k}: "{s}"')
        return "\n".join(lines) + "\n"


def gh_get_json(url: str, token: str) -> object:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "fossrevive-fdroid-builder"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def select_releases(
    rels: list[dict],
    *,
    prefer_beta: bool,
    include_ephemeral: bool,
    max_releases: int = 5,
) -> list[dict]:
    """Select up to max_releases non-draft APK releases ordered newest-first for past-release history."""
    valid = [
        r for r in rels
        if not r.get("draft") and any(str(a.get("name", "")).endswith(".apk") for a in (r.get("assets") or []))
    ]
    if not include_ephemeral:
        valid = [r for r in valid if not EPHEMERAL_DEV_RE.match(str(r.get("tag_name") or ""))]
    if not valid:
        return []

    def _rank(r: dict) -> int:
        t = str(r.get("tag_name") or "")
        if not prefer_beta:
            return 0 if not EPHEMERAL_DEV_RE.match(t) else 1
        if r.get("prerelease") is False and STABLE_SEMVER_RE.match(t):
            return 0
        if "-beta" in t.lower() and not EPHEMERAL_DEV_RE.match(t):
            return 1
        if not EPHEMERAL_DEV_RE.match(t):
            return 2
        return 3

    ordered = sorted(valid, key=_rank)
    return ordered[: max(1, int(max_releases))]


def inspect_apk_info(apk_path: pathlib.Path, fallback_pkg: str) -> tuple[str, int, list[str]]:
    """Return (exact packageName, versionCode, sorted application-icon paths) via aapt dump badging."""
    try:
        out = subprocess.check_output(["aapt", "dump", "badging", str(apk_path)], text=True, encoding="utf-8", errors="replace")
    except Exception:
        return fallback_pkg, 0, []
    m_pkg = re.search(r"package:\s+name='([^']+)'", out)
    m_vc = re.search(r"versionCode='(\d+)'", out)
    pkg = m_pkg.group(1).strip() if m_pkg else fallback_pkg
    vcode = int(m_vc.group(1)) if m_vc else 0
    icons = sorted(
        [(int(m.group(1)), m.group(2)) for m in re.finditer(r"application-icon-(\d+):'([^']+)'", out)],
        key=lambda t: t[0],
        reverse=True,
    )
    return pkg, vcode, [p for _, p in icons]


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


def verify_index_v2(index_path: pathlib.Path, expected_pkgs: set[str], channel_id: str) -> dict[str, int]:
    data = json.loads(index_path.read_text(encoding="utf-8"))
    pkgs = data.get("packages") or {}
    found_keys = set(pkgs.keys())
    print(f"[{channel_id}] INDEX_V2_PACKAGES_COUNT={len(pkgs)} KEYS={sorted(found_keys)}", flush=True)
    if found_keys != expected_pkgs:
        raise RuntimeError(
            f"[{channel_id}] Package mismatch in index-v2.json: expected={sorted(expected_pkgs)} found={sorted(found_keys)}"
        )
    ver_counts: dict[str, int] = {}
    for pid, entry in sorted(pkgs.items()):
        md = entry.get("metadata") or {}
        vers = entry.get("versions") or {}
        v_summary = sorted(
            {
                (int((v.get("manifest") or {}).get("versionCode") or 0), str((v.get("manifest") or {}).get("versionName") or ""))
                for v in vers.values()
            },
            reverse=True,
        )
        ver_counts[pid] = len(v_summary)
        has_icon = bool(md.get("icon"))
        has_cats = bool(md.get("categories"))
        has_desc = bool(md.get("description"))
        has_sum = bool(md.get("summary"))
        print(
            f"[{channel_id}] APP[{pid}]: versions={v_summary} apks={len(vers)} icon={has_icon} cats={md.get('categories')} sum={has_sum} desc={has_desc}",
            flush=True,
        )
        if not (has_icon and has_cats and has_desc and has_sum) or len(vers) == 0:
            raise RuntimeError(f"[{channel_id}] Incomplete metadata/versions for {pid}")
    return ver_counts


def build_channel(
    ch: dict,
    *,
    rels_cache: dict[str, list[dict]],
    apk_cache_dir: pathlib.Path,
    runner_tmp: pathlib.Path,
    ks_path: pathlib.Path,
    ks_pass: str,
    ks_alias: str,
    fp_hex: str,
) -> dict:
    """Build a single signed F-Droid repo channel directory and return summary metadata."""
    ch_id = ch["id"]
    if not str(ch["url"]).rstrip("/").endswith("/repo"):
        raise ValueError(f"[{ch_id}] fdroidserver requires repo_url to end with /repo: got {ch['url']!r}")

    work_dir = runner_tmp / f"fdroid_{ch_id}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    repo_dir = work_dir / "repo"
    meta_dir = work_dir / "metadata"
    repo_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)

    pkg_records: dict[str, dict] = {}
    seen_pkg_vcodes: dict[str, set[int]] = {}
    seen_filenames: set[str] = set()

    for slug in ch["app_slugs"]:
        app = cat.APPS_BY_SLUG[slug]
        rels = rels_cache.get(slug) or []
        chosen = select_releases(
            rels,
            prefer_beta=bool(app["prefer_beta"]),
            include_ephemeral=bool(ch["include_ephemeral"]),
            max_releases=int(ch["max_releases_per_app"]),
        )
        if not chosen:
            print(f"[{ch_id}] WARN: no APK releases found for {slug}", flush=True)
            continue

        for rel in chosen:
            tag = str(rel.get("tag_name") or app["fallback_tag"])
            apks = [a for a in (rel.get("assets") or []) if str(a.get("name", "")).endswith(".apk")]
            rel_vcodes_added: dict[str, set[int]] = {}

            for a in apks:
                aname = str(a["name"])
                safe_cache = apk_cache_dir / f"{slug.replace('/', '_')}__{tag}__{aname}"
                if not safe_cache.is_file():
                    req = urllib.request.Request(
                        str(a["browser_download_url"]),
                        headers={"User-Agent": "fossrevive-fdroid-builder"},
                    )
                    with urllib.request.urlopen(req, timeout=180) as dl:
                        safe_cache.write_bytes(dl.read())

                pkg_id, vcode, aapt_icons = inspect_apk_info(safe_cache, app["fallback_pkg"])
                if not pkg_id.startswith(CANONICAL_PKG_PREFIX):
                    print(f"[{ch_id}] SKIP_LEGACY_PKG[{slug}@{tag}]: {aname} pkg={pkg_id}", flush=True)
                    continue

                prev_vcodes = seen_pkg_vcodes.setdefault(pkg_id, set())
                if vcode > 0 and vcode in prev_vcodes and vcode not in rel_vcodes_added.get(pkg_id, set()):
                    print(f"[{ch_id}] SKIP_DUP_VCODE[{slug}@{tag}]: {aname} pkg={pkg_id} vcode={vcode}", flush=True)
                    continue

                dest_name = aname if aname not in seen_filenames else f"{tag}-{aname}"
                seen_filenames.add(dest_name)
                dest = repo_dir / dest_name
                shutil.copy2(safe_cache, dest)
                rel_vcodes_added.setdefault(pkg_id, set()).add(vcode)
                prev_vcodes.add(vcode)

                if pkg_id not in pkg_records:
                    icon_src = cat.write_app_metadata(meta_dir, pkg_id, app, dest, aapt_icons)
                    disp = app["dev_name"] if pkg_id.endswith(".dev") and app.get("dev_name") else app["name"]
                    pkg_records[pkg_id] = {
                        "slug": slug,
                        "name": disp,
                        "pkg_id": pkg_id,
                        "tag": tag,
                        "tags": [tag],
                        "summary": app["summary"],
                        "apk_count": 1,
                        "versions_count": 1,
                    }
                    print(f"[{ch_id}] META[{slug}@{tag}]: pkg={pkg_id} vcode={vcode} icon_src={icon_src}", flush=True)
                else:
                    rec = pkg_records[pkg_id]
                    rec["apk_count"] += 1
                    if tag not in rec["tags"]:
                        rec["tags"].append(tag)
                print(f"[{ch_id}] STAGED[{slug}@{tag}]: {dest_name} ({dest.stat().st_size} B, vcode={vcode})", flush=True)

    if not pkg_records:
        raise RuntimeError(f"[{ch_id}] Zero canonical APKs staged")

    cat.make_badge_icon_png(ch["badge_text"], ch["badge_color"], work_dir / "fdroid-icon.png")

    cfg_file = work_dir / "config.yml"
    cfg_file.write_text(
        _dump_yaml({
            "repo_url": ch["url"],
            "repo_name": ch["repo_name"],
            "repo_description": ch["repo_description"],
            "repo_icon": "fdroid-icon.png",
            "archive_older": 0,
            "keystore": str(ks_path),
            "repo_keyalias": ks_alias,
            "keystorepass": ks_pass,
            "keypass": ks_pass,
            "keydname": "CN=FOSSRevive, OU=Android, O=FOSSRevive, C=IN",
        }),
        encoding="utf-8",
    )
    os.chmod(cfg_file, 0o600)

    try:
        subprocess.check_call(
            ["fdroid", "update", "--create-metadata", "--use-date-from-apk", "--pretty"],
            cwd=str(work_dir),
        )
    finally:
        cfg_file.unlink(missing_ok=True)

    ver_counts = verify_index_v2(repo_dir / "index-v2.json", set(pkg_records.keys()), ch_id)
    for pid, rec in pkg_records.items():
        rec["versions_count"] = ver_counts.get(pid, len(rec["tags"]))

    add_uri = f"fdroidrepos://fossrevive.github.io/fdroid-repo/{ch['subdir']}?fingerprint={fp_hex}"
    import qrcode
    qr_path = work_dir / ch["qr_filename"]
    qrcode.make(add_uri).save(qr_path)

    return {
        "id": ch_id,
        "subdir": ch["subdir"],
        "url": ch["url"],
        "repo_name": ch["repo_name"],
        "add_uri": add_uri,
        "qr_filename": ch["qr_filename"],
        "qr_path": qr_path,
        "repo_dir": repo_dir,
        "apps": list(pkg_records.values()),
    }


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

    rels_cache: dict[str, list[dict]] = {}
    for app in cat.APPS_CFG:
        slug = app["slug"]
        rels = gh_get_json(f"https://api.github.com/repos/{slug}/releases?per_page=20", tok)
        rels_cache[slug] = rels if isinstance(rels, list) else []

    apk_cache_dir = runner_tmp / "apk_cache"
    if apk_cache_dir.exists():
        shutil.rmtree(apk_cache_dir)
    apk_cache_dir.mkdir(parents=True)

    channels_built: list[dict] = []
    for ch in cat.CHANNELS_CFG:
        channels_built.append(
            build_channel(
                ch,
                rels_cache=rels_cache,
                apk_cache_dir=apk_cache_dir,
                runner_tmp=runner_tmp,
                ks_path=ks_path,
                ks_pass=ks_pass,
                ks_alias=ks_alias,
                fp_hex=fp_hex,
            )
        )

    obtainium_raw, obtainium_deep_uri = fetch_obtainium_pack()
    index_html = cat.render_index_html(channels_built, fp_spaced, obtainium_deep_uri)

    pub_dir = runner_tmp / "gh_pages_out"
    if pub_dir.exists():
        shutil.rmtree(pub_dir)
    pub_dir.mkdir(parents=True)
    (pub_dir / "index.html").write_text(index_html, encoding="utf-8")
    (pub_dir / ".nojekyll").write_text("", encoding="utf-8")
    (pub_dir / "fossrevive-obtainium.json").write_text(obtainium_raw, encoding="utf-8")

    info_channels = {}
    for ch in channels_built:
        shutil.copy2(ch["qr_path"], pub_dir / ch["qr_filename"])
        target_sub = pub_dir / ch["subdir"]
        target_sub.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ch["repo_dir"], target_sub)
        info_channels[ch["id"]] = {
            "repo_name": ch["repo_name"],
            "repo_url": ch["url"],
            "add_uri": ch["add_uri"],
            "apps_count": len(ch["apps"]),
            "apps": [
                {"pkg_id": a["pkg_id"], "tags": a["tags"], "versions_count": a["versions_count"]}
                for a in ch["apps"]
            ],
        }

    official_info = info_channels["official"]
    (pub_dir / "repo-info.json").write_text(
        json.dumps(
            {
                "repo_url": official_info["repo_url"],
                "fingerprint": fp_hex,
                "add_uri": official_info["add_uri"],
                "apps_count": official_info["apps_count"],
                "channels": info_channels,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(
        f"FDROID_DUAL_BUILD_OK=1 OFFICIAL_APPS={official_info['apps_count']} "
        f"DEV_APPS={info_channels['dev']['apps_count']} FP={fp_hex}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
