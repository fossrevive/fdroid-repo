"""Build signed FOSSRevive F-Droid repo + 1-tap F-Droid & Obtainium Add/Download Page."""
from __future__ import annotations

import base64
import html
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

# (slug, name, pkg_id, summary, fallback_tag, prefer_beta_over_dev)
APPS_CFG = [
    ("fossrevive/madhumangal", "Madhumangal Beta", "io.github.fossrevive.madhumangal.beta", "Offline-first AI personal assistant with OCR, QR, and local voice.", "v0.2.0-beta.7", True),
    ("fossrevive/madhu-qr", "Madhu QR", "io.github.fossrevive.qr", "Zero-permission on-screen UPI & QR scanner.", "v0.1.0-dev", False),
    ("fossrevive/madhu-stt", "Madhu STT", "io.github.fossrevive.stt", "Shared offline Sherpa-ONNX speech-to-text & diarization plugin.", "v0.1.0-dev", False),
    ("fossrevive/madhu-toggles", "Madhu Toggles", "io.github.fossrevive.toggles", "Custom Quick Settings toggles utility (zero Internet).", "v0.1.0-dev", False),
    ("fossrevive/madhu-assistant", "Madhu Assistant", "io.github.fossrevive.assistant", "Modular plugin-host assistant shell (zero Internet).", "v0.1.0-dev", False),
    ("fossrevive/madhu-db-viewer", "Madhu DB Viewer", "io.github.fossrevive.dbviewer", "Offline SQLite/Room developer database inspector.", "v0.1.0-dev", False),
]
REPO_URL = "https://fossrevive.github.io/fdroid-repo/repo"
OBTAINIUM_RAW_URL = "https://raw.githubusercontent.com/fossrevive/.github/main/fossrevive-obtainium.json"
STABLE_SEMVER_RE = re.compile(r"^v([1-9]\d*)\.\d+\.\d+$")
EPHEMERAL_DEV_RE = re.compile(r"^dev-\d{8}-\d{4}$", re.IGNORECASE)


def gh_get_json(url: str, token: str) -> object:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "fossrevive-fdroid-builder"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def select_release(rels: list[dict], prefer_beta_over_dev: bool) -> dict | None:
    valid = [
        r for r in rels
        if not r.get("draft") and any(str(a.get("name", "")).endswith(".apk") for a in (r.get("assets") or []))
    ]
    if not valid:
        return None
    if prefer_beta_over_dev:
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


def fetch_obtainium_pack() -> tuple[str, str]:
    try:
        req = urllib.request.Request(OBTAINIUM_RAW_URL, headers={"User-Agent": "fossrevive-fdroid-builder"})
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


def render_index_html(
    add_uri: str,
    fp_spaced: str,
    downloaded: list[tuple[str, str, str, str, str, int]],
    obtainium_deep_uri: str,
) -> str:
    rows_html = []
    for slug, name, pkg_id, tag, summary, cnt in downloaded:
        rows_html.append(
            f"<tr><td><strong>{html.escape(name)}</strong><br><small>{html.escape(summary)}</small></td>"
            f"<td><code>{html.escape(pkg_id)}</code></td>"
            f"<td><code>{html.escape(tag)}</code> ({cnt} APK{'s' if cnt != 1 else ''})</td>"
            f"<td><a href='https://github.com/{html.escape(slug)}/releases'>Releases</a></td></tr>"
        )
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n'
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '  <title>FOSSRevive — F-Droid Repo &amp; Obtainium Setup</title>\n'
        '  <style>\n'
        '    :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#2f81f7; --green:#238636; }\n'
        '    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }\n'
        '    .wrap { max-width:860px; margin:0 auto; padding:24px 16px 48px; }\n'
        '    .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:18px; }\n'
        '    h1 { margin:0 0 6px; font-size:1.7rem; } h2 { margin:0 0 10px; font-size:1.25rem; }\n'
        '    .muted { color:var(--muted); }\n'
        '    .cta-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:14px 0; }\n'
        '    .btn { display:inline-block; background:var(--green); color:#fff; text-decoration:none; font-weight:600; padding:11px 16px; border-radius:10px; }\n'
        '    .btn.alt { background:var(--accent); } .btn.ghost { background:#21262d; border:1px solid var(--border); color:var(--text); }\n'
        '    .qr-wrap { display:flex; flex-wrap:wrap; gap:18px; align-items:center; margin-top:12px; }\n'
        '    .qr-wrap img { width:184px; height:184px; background:#fff; padding:8px; border-radius:10px; }\n'
        '    code { background:#0b0f14; border:1px solid var(--border); padding:2px 6px; border-radius:6px; font-size:0.88em; word-break:break-all; }\n'
        '    table { width:100%; border-collapse:collapse; margin-top:8px; }\n'
        '    th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--border); vertical-align:top; }\n'
        '    a { color:#58a6ff; } ol, ul { padding-left:20px; }\n'
        '  </style>\n</head>\n<body>\n  <div class="wrap">\n'
        '    <div class="card" id="fdroid">\n'
        '      <h1>FOSSRevive F-Droid Repository</h1>\n'
        '      <p class="muted">Offline-first, zero-telemetry open-source Android ecosystem. Install &amp; auto-update all 6 apps with F-Droid, Neo Store, Droid-ify, or Obtainium.</p>\n'
        '      <div class="cta-row">\n'
        f'        <a class="btn" href="{html.escape(add_uri, quote=True)}">+ Add to F-Droid / Neo Store</a>\n'
        '        <a class="btn alt" href="#obtainium">Obtainium Setup &amp; Download</a>\n'
        '        <a class="btn ghost" href="https://github.com/fossrevive">GitHub Release Hub</a>\n'
        '        <a class="btn ghost" href="https://t.me/fossrevive/3">Telegram Releases</a>\n'
        '      </div>\n'
        '      <div class="qr-wrap">\n'
        '        <img src="fdroid-qr.png" alt="Scan to add FOSSRevive F-Droid repository" />\n'
        '        <div>\n'
        f'          <p><strong>Repo URL:</strong><br><code>{REPO_URL}</code></p>\n'
        f'          <p><strong>Signing Fingerprint (SHA-256):</strong><br><code>{fp_spaced}</code></p>\n'
        '          <p class="muted">On Android, tap the green button above or scan the QR code inside F-Droid / Neo Store / Droid-ify.</p>\n'
        '        </div>\n'
        '      </div>\n'
        '    </div>\n'
        '    <div class="card" id="obtainium">\n'
        '      <h2>Obtainium — 1-Tap Setup &amp; JSON Download</h2>\n'
        '      <p class="muted">Prefer direct GitHub Releases auto-updates via Obtainium? Use 1-tap import (if installed) or download the JSON pack below.</p>\n'
        '      <div class="cta-row">\n'
        f'        <a class="btn alt" href="{html.escape(obtainium_deep_uri, quote=True)}">+ Open in Obtainium (All 6 Apps)</a>\n'
        '        <a class="btn ghost" href="fossrevive-obtainium.json" download="fossrevive-obtainium.json">Download fossrevive-obtainium.json</a>\n'
        '        <a class="btn ghost" href="https://github.com/ImranR98/Obtainium/releases">Get Obtainium</a>\n'
        '      </div>\n'
        '      <ol>\n'
        '        <li><strong>Fastest (Obtainium already installed):</strong> Tap <em>+ Open in Obtainium (All 6 Apps)</em> and confirm import.</li>\n'
        '        <li><strong>Manual JSON Import:</strong> Tap <em>Download fossrevive-obtainium.json</em>, then open <strong>Obtainium</strong> &rarr; <em>Import/Export</em> &rarr; <em>Obtainium Import</em> and select the file.</li>\n'
        '      </ol>\n'
        '    </div>\n'
        '    <div class="card" id="apps">\n'
        f'      <h2>Indexed Apps ({len(downloaded)} Apps)</h2>\n'
        '      <table>\n'
        '        <thead><tr><th>App</th><th>Package ID</th><th>Track</th><th>Releases</th></tr></thead>\n'
        f'        <tbody>{"".join(rows_html)}</tbody>\n'
        '      </table>\n'
        '    </div>\n'
        '    <div class="card" id="tracks">\n'
        '      <h2>Release Tracks &amp; ABI Guide</h2>\n'
        '      <ul>\n'
        '        <li><strong>Stable (<code>v1.0+</code>):</strong> Go-to for all general users (upcoming, not yet released).</li>\n'
        '        <li><strong>Beta (<code>v0.2.x-beta</code>):</strong> Early release for testers &mdash; more stable than Dev, not for all users.</li>\n'
        '        <li><strong>Dev (<code>v0.1.x-dev</code>):</strong> Rolling development snapshots for companion apps.</li>\n'
        '        <li><strong>ABI Tip:</strong> F-Droid &amp; Obtainium select the right ABI automatically (<code>arm64-v8a</code> for 95%+ of modern Android phones).</li>\n'
        '      </ul>\n'
        '      <p><strong>Feedback:</strong> <a href="mailto:fossrevive@proton.me">fossrevive@proton.me</a> (zero-permission suggestions box)</p>\n'
        '    </div>\n'
        '  </div>\n</body>\n</html>\n'
    )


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

    downloaded: list[tuple[str, str, str, str, str, int]] = []
    for slug, name, pkg_id, summary, fallback_tag, prefer_beta in APPS_CFG:
        rels = gh_get_json(f"https://api.github.com/repos/{slug}/releases?per_page=15", tok)
        if not isinstance(rels, list):
            continue
        target_rel = select_release(rels, prefer_beta_over_dev=prefer_beta)
        if not target_rel:
            print(f"WARN: no APK release found for {slug}", flush=True)
            continue
        tag = str(target_rel.get("tag_name") or fallback_tag)
        apks = [a for a in (target_rel.get("assets") or []) if str(a.get("name", "")).endswith(".apk")]
        kept = 0
        for a in apks:
            aname = str(a["name"])
            dest = repo_dir / aname
            req = urllib.request.Request(str(a["browser_download_url"]), headers={"User-Agent": "fossrevive-fdroid-builder"})
            with urllib.request.urlopen(req, timeout=180) as dl:
                dest.write_bytes(dl.read())
            kept += 1
            print(f"FETCHED[{slug}@{tag}]: {aname} ({dest.stat().st_size} B)", flush=True)
        (meta_dir / f"{pkg_id}.yml").write_text(
            f"Categories:\n  - System\nLicense: AGPL-3.0-or-later\n"
            f"SourceCode: https://github.com/{slug}\n"
            f"IssueTracker: https://github.com/{slug}/issues\n"
            f"AutoName: {name}\nSummary: {summary}\nDescription: |\n  {summary}\n",
            encoding="utf-8",
        )
        downloaded.append((slug, name, pkg_id, tag, summary, kept))

    if not downloaded:
        print("ERROR: zero APKs downloaded", flush=True)
        return 1

    cfg_file = work_dir / "config.yml"
    cfg_file.write_text(
        f"repo_url: {REPO_URL}\n"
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

    from PIL import Image, ImageDraw
    ic = Image.new("RGBA", (192, 192), (18, 28, 45, 255))
    dr = ImageDraw.Draw(ic)
    dr.rounded_rectangle([16, 16, 176, 176], radius=36, fill=(28, 126, 214, 255))
    dr.rounded_rectangle([54, 54, 138, 138], radius=20, fill=(240, 246, 255, 255))
    ic.save(repo_dir / "fdroid-icon.png", format="PNG")

    try:
        subprocess.check_call(["fdroid", "update", "--create-metadata", "--use-date-from-apk", "--pretty"], cwd=str(work_dir))
    finally:
        cfg_file.unlink(missing_ok=True)

    add_uri = f"fdroidrepos://fossrevive.github.io/fdroid-repo/repo?fingerprint={fp_hex}"
    import qrcode
    qrcode.make(add_uri).save(work_dir / "fdroid-qr.png")

    obtainium_raw, obtainium_deep_uri = fetch_obtainium_pack()
    index_html = render_index_html(add_uri, fp_spaced, downloaded, obtainium_deep_uri)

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
        json.dumps({"repo_url": REPO_URL, "fingerprint": fp_hex, "add_uri": add_uri, "apps_count": len(downloaded)}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"FDROID_BUILD_OK=1 APPS={len(downloaded)} FP={fp_hex}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
