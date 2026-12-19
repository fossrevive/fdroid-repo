"""Build signed maturity-gated dual-channel (/repo & /dev/repo) F-Droid repos with history."""
from __future__ import annotations

import base64, json, os, pathlib, re, shutil, subprocess, sys, urllib.parse, urllib.request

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
        return "\n".join(f'{k}: "{str(v).replace(chr(92), chr(92)*2).replace(chr(34), chr(92)+chr(34))}"' for k, v in obj.items()) + "\n"


def gh_get_json(url: str, token: str) -> object:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "fossrevive-fdroid-builder"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def is_mature_release(rel: dict) -> bool:
    """True only for public General (v1.0+ non-prerelease) or Beta (-beta tag) releases."""
    tag = str(rel.get("tag_name") or "").strip()
    if cat.is_nightly_tag(tag):
        return False
    if EPHEMERAL_DEV_RE.match(tag):
        return False
    if "-beta" in tag.lower():
        return True
    return bool(rel.get("prerelease") is False and STABLE_SEMVER_RE.match(tag))


def select_releases(rels: list[dict], *, prefer_beta: bool, include_ephemeral: bool, require_mature_track: bool = False, exclude_mature_track: bool = False, max_releases: int = 5) -> list[dict]:
    valid = [
        r for r in rels
        if not r.get("draft")
        and not cat.is_nightly_tag(str(r.get("tag_name") or ""))
        and any(str(a.get("name", "")).endswith(".apk") for a in (r.get("assets") or []))
    ]
    if require_mature_track:
        valid = [r for r in valid if is_mature_release(r)]
    if exclude_mature_track:
        valid = [r for r in valid if not is_mature_release(r)]
    elif not include_ephemeral:
        valid = [r for r in valid if not EPHEMERAL_DEV_RE.match(str(r.get("tag_name") or ""))]
    if not valid:
        return []

    def _rank(r: dict) -> int:
        t = str(r.get("tag_name") or "")
        if not prefer_beta:
            return 0 if not EPHEMERAL_DEV_RE.match(t) else 1
        if r.get("prerelease") is False and STABLE_SEMVER_RE.match(t):
            return 0
        return 1 if ("-beta" in t.lower() and not EPHEMERAL_DEV_RE.match(t)) else (2 if not EPHEMERAL_DEV_RE.match(t) else 3)

    return sorted(valid, key=_rank)[: max(1, int(max_releases))]


def inspect_apk_info(apk_path: pathlib.Path, fallback_pkg: str) -> tuple[str, int, list[str]]:
    try:
        out = subprocess.check_output(["aapt", "dump", "badging", str(apk_path)], text=True, encoding="utf-8", errors="replace")
    except Exception:
        return fallback_pkg, 0, []
    m_pkg = re.search(r"package:\s+name='([^']+)'", out)
    m_vc = re.search(r"versionCode='(\d+)'", out)
    icons = sorted([(int(m.group(1)), m.group(2)) for m in re.finditer(r"application-icon-(\d+):'([^']+)'", out)], key=lambda t: t[0], reverse=True)
    return (m_pkg.group(1).strip() if m_pkg else fallback_pkg), (int(m_vc.group(1)) if m_vc else 0), [p for _, p in icons]


def fetch_obtainium_pack() -> tuple[str, str]:
    try:
        with urllib.request.urlopen(urllib.request.Request(cat.OBTAINIUM_RAW_URL, headers={"User-Agent": "fossrevive-fdroid-builder"}), timeout=30) as resp:
            raw_txt = resp.read().decode("utf-8", errors="replace")
            apps_arr = (json.loads(raw_txt) or {}).get("apps") or []
            if apps_arr:
                return raw_txt, "obtainium://apps/" + urllib.parse.quote(json.dumps(apps_arr, separators=(",", ":")), safe="")
    except Exception as exc:
        print(f"WARN: failed fetching obtainium pack: {exc!r}", flush=True)
    return '{"apps":[]}\n', "obtainium://add/https://github.com/fossrevive/madhumangal"



def is_debug_signed_apk(apk_path: pathlib.Path) -> tuple[bool, str]:
    """Return (True, reason) if APK is debuggable or signed with CN=Android Debug."""
    try:
        bad = subprocess.check_output(["aapt", "dump", "badging", str(apk_path)], text=True, encoding="utf-8", errors="replace")
        if "application-debuggable" in bad:
            return True, "debuggable"
    except Exception:
        pass
    try:
        sig = subprocess.check_output(["apksigner", "verify", "--print-certs", str(apk_path)], text=True, encoding="utf-8", errors="replace", stderr=subprocess.STDOUT)
        if "CN=Android Debug" in sig:
            return True, "CN=Android Debug"
    except Exception:
        pass
    return False, ""

def verify_index_v2(index_path: pathlib.Path, expected_pkgs: set[str], channel_id: str) -> dict[str, int]:
    pkgs = (json.loads(index_path.read_text(encoding="utf-8")) or {}).get("packages") or {}
    found_keys = set(pkgs.keys())
    print(f"[{channel_id}] INDEX_V2_PACKAGES_COUNT={len(pkgs)} KEYS={sorted(found_keys)}", flush=True)
    if found_keys != expected_pkgs:
        raise RuntimeError(f"[{channel_id}] Package mismatch: expected={sorted(expected_pkgs)} found={sorted(found_keys)}")
    ver_counts: dict[str, int] = {}
    for pid, entry in sorted(pkgs.items()):
        md, vers = entry.get("metadata") or {}, entry.get("versions") or {}
        v_sum = sorted({(int((v.get("manifest") or {}).get("versionCode") or 0), str((v.get("manifest") or {}).get("versionName") or "")) for v in vers.values()}, reverse=True)
        ver_counts[pid] = len(v_sum)
        ok = bool(md.get("icon") and md.get("categories") and md.get("description") and md.get("summary")) and len(vers) > 0
        print(f"[{channel_id}] APP[{pid}]: versions={v_sum} apks={len(vers)} meta_ok={ok}", flush=True)
        if not ok:
            raise RuntimeError(f"[{channel_id}] Incomplete metadata/versions for {pid}")
    return ver_counts


def build_channel(ch: dict, *, rels_cache: dict[str, list[dict]], apk_cache_dir: pathlib.Path, runner_tmp: pathlib.Path, ks_path: pathlib.Path, ks_pass: str, ks_alias: str, fp_hex: str) -> dict:
    ch_id = ch["id"]
    if not str(ch.get("url") or "").endswith("/repo"):
        raise RuntimeError(f"[{ch_id}] repo_url must end with /repo: {ch.get('url')}")
    work_dir = runner_tmp / f"fdroid_{ch_id}"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    repo_dir, meta_dir = work_dir / "repo", work_dir / "metadata"
    repo_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)
    pkg_records: dict[str, dict] = {}
    seen_pkg_vcodes: dict[str, set[int]] = {}
    seen_filenames: set[str] = set()

    for slug in ch["app_slugs"]:
        app = cat.APPS_BY_SLUG[slug]
        chosen = select_releases(rels_cache.get(slug) or [], prefer_beta=bool(app["prefer_beta"]), include_ephemeral=bool(ch["include_ephemeral"]), require_mature_track=bool(ch.get("require_mature_track", False)), exclude_mature_track=bool(ch.get("exclude_mature_track", False)), max_releases=int(ch["max_releases_per_app"]))
        for rel in chosen:
            tag = str(rel.get("tag_name") or app["fallback_tag"])
            if cat.is_nightly_tag(tag):
                print(f"SKIP_NIGHTLY_TAG[{ch_id}]: {slug} {tag}", flush=True)
                continue
            rel_vcodes: dict[str, set[int]] = {}
            for a in [x for x in (rel.get("assets") or []) if str(x.get("name", "")).endswith(".apk")]:
                aname = str(a["name"])
                safe_cache = apk_cache_dir / f"{slug.replace('/', '_')}__{tag}__{aname}"
                if not safe_cache.is_file():
                    with urllib.request.urlopen(urllib.request.Request(str(a["browser_download_url"]), headers={"User-Agent": "fossrevive-fdroid-builder"}), timeout=180) as dl:
                        safe_cache.write_bytes(dl.read())
                pkg_id, vcode, aapt_icons = inspect_apk_info(safe_cache, app["fallback_pkg"])
                is_dbg, dbg_reason = is_debug_signed_apk(safe_cache)
                if is_dbg:
                    print(f"SKIP_DEBUG_APK: {safe_cache.name} ({dbg_reason})", flush=True)
                    continue
                if not pkg_id.startswith(CANONICAL_PKG_PREFIX):
                    continue
                prev_vc = seen_pkg_vcodes.setdefault(pkg_id, set())
                if vcode > 0 and vcode in prev_vc and vcode not in rel_vcodes.get(pkg_id, set()):
                    continue
                dest_name = aname if aname not in seen_filenames else f"{tag}-{aname}"
                seen_filenames.add(dest_name)
                dest = repo_dir / dest_name
                shutil.copy2(safe_cache, dest)
                rel_vcodes.setdefault(pkg_id, set()).add(vcode)
                prev_vc.add(vcode)
                if pkg_id not in pkg_records:
                    cat.write_app_metadata(meta_dir, pkg_id, app, dest, aapt_icons)
                    disp = app["dev_name"] if pkg_id.endswith(".dev") and app.get("dev_name") else app["name"]
                    pkg_records[pkg_id] = {"slug": slug, "name": disp, "pkg_id": pkg_id, "tag": tag, "tags": [tag], "summary": app["summary"], "apk_count": 1, "versions_count": 1}
                else:
                    pkg_records[pkg_id]["apk_count"] += 1
                    if tag not in pkg_records[pkg_id]["tags"]:
                        pkg_records[pkg_id]["tags"].append(tag)

    if not pkg_records:
        raise RuntimeError(f"[{ch_id}] Zero canonical APKs staged")
    cat.make_badge_icon_png(ch["badge_text"], ch["badge_color"], work_dir / "fdroid-icon.png")
    cfg_file = work_dir / "config.yml"
    cfg_file.write_text(_dump_yaml({"repo_url": ch["url"], "repo_name": ch["repo_name"], "repo_description": ch["repo_description"], "repo_icon": "fdroid-icon.png", "archive_older": 0, "keystore": str(ks_path), "repo_keyalias": ks_alias, "keystorepass": ks_pass, "keypass": ks_pass, "keydname": "CN=FOSSRevive, OU=Android, O=FOSSRevive, C=IN"}), encoding="utf-8")
    os.chmod(cfg_file, 0o600)
    try:
        subprocess.check_call(["fdroid", "update", "--create-metadata", "--use-date-from-apk", "--pretty"], cwd=str(work_dir))
    finally:
        cfg_file.unlink(missing_ok=True)

    ver_counts = verify_index_v2(repo_dir / "index-v2.json", set(pkg_records.keys()), ch_id)
    for pid, rec in pkg_records.items():
        rec["versions_count"] = ver_counts.get(pid, len(rec["tags"]))
    add_uri = f"fdroidrepos://fossrevive.github.io/fdroid-repo/{ch['subdir']}?fingerprint={fp_hex}"
    import qrcode
    qr_path = work_dir / ch["qr_filename"]
    qrcode.make(add_uri).save(qr_path)
    return {"id": ch_id, "subdir": ch["subdir"], "url": ch["url"], "repo_name": ch["repo_name"], "add_uri": add_uri, "qr_filename": ch["qr_filename"], "qr_path": qr_path, "repo_dir": repo_dir, "apps": list(pkg_records.values())}


def main() -> int:
    tok, ks_b64, ks_pass = os.environ.get("GITHUB_TOKEN", "").strip(), os.environ.get("FDROID_KEYSTORE_B64", "").strip(), os.environ.get("FDROID_KEYSTORE_PASS", "").strip()
    ks_alias = os.environ.get("FDROID_KEY_ALIAS", "fossrevive-fdroid").strip()
    if not ks_b64 or not ks_pass:
        return 1
    runner_tmp = pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp"))
    ks_path = runner_tmp / "fossrevive-fdroid-repo.p12"
    ks_path.write_bytes(base64.b64decode(ks_b64))
    os.chmod(ks_path, 0o600)
    kt_out = subprocess.check_output(["keytool", "-list", "-v", "-keystore", str(ks_path), "-storepass", ks_pass, "-alias", ks_alias], text=True, encoding="utf-8", errors="replace")
    m_fp = re.search(r"SHA256:\s*([0-9A-Fa-f:]+)", kt_out)
    if not m_fp:
        return 1
    fp_hex = m_fp.group(1).replace(":", "").upper()
    fp_spaced = " ".join(fp_hex[i : i + 4] for i in range(0, len(fp_hex), 4))
    rels_cache = {a["slug"]: (r if isinstance((r := gh_get_json(f"https://api.github.com/repos/{a['slug']}/releases?per_page=20", tok)), list) else []) for a in cat.APPS_CFG}
    apk_cache_dir = runner_tmp / "apk_cache"
    shutil.rmtree(apk_cache_dir, ignore_errors=True)
    apk_cache_dir.mkdir(parents=True)
    channels_built = [build_channel(ch, rels_cache=rels_cache, apk_cache_dir=apk_cache_dir, runner_tmp=runner_tmp, ks_path=ks_path, ks_pass=ks_pass, ks_alias=ks_alias, fp_hex=fp_hex) for ch in cat.CHANNELS_CFG]
    obtainium_raw, obtainium_deep_uri = fetch_obtainium_pack()
    pub_dir = runner_tmp / "gh_pages_out"
    shutil.rmtree(pub_dir, ignore_errors=True)
    pub_dir.mkdir(parents=True)
    (pub_dir / "index.html").write_text(cat.render_index_html(channels_built, fp_spaced, obtainium_deep_uri), encoding="utf-8")
    (pub_dir / ".nojekyll").write_text("", encoding="utf-8")
    (pub_dir / "fossrevive-obtainium.json").write_text(obtainium_raw, encoding="utf-8")
    info_ch = {}
    for ch in channels_built:
        shutil.copy2(ch["qr_path"], pub_dir / ch["qr_filename"])
        (pub_dir / ch["subdir"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ch["repo_dir"], pub_dir / ch["subdir"])
        info_ch[ch["id"]] = {"repo_name": ch["repo_name"], "repo_url": ch["url"], "add_uri": ch["add_uri"], "apps_count": len(ch["apps"]), "apps": [{"pkg_id": a["pkg_id"], "tags": a["tags"], "versions_count": a["versions_count"]} for a in ch["apps"]]}
    off = info_ch["official"]
    (pub_dir / "repo-info.json").write_text(json.dumps({"repo_url": off["repo_url"], "fingerprint": fp_hex, "add_uri": off["add_uri"], "apps_count": off["apps_count"], "channels": info_ch}, indent=2) + "\n", encoding="utf-8")
    print(f"FDROID_DUAL_BUILD_OK=1 OFFICIAL_APPS={off['apps_count']} DEV_APPS={info_ch['dev']['apps_count']} FP={fp_hex}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
