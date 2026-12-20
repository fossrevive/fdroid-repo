"""App catalog, maturity-gated dual-channel config, Fastlane metadata & HTML renderer."""
from __future__ import annotations

import html
import io
import os
import pathlib
import re
import zipfile

BASE_PAGES_URL = "https://fossrevive.github.io/fdroid-repo"
OFFICIAL_REPO_URL = f"{BASE_PAGES_URL}/repo"
DEV_REPO_URL = f"{BASE_PAGES_URL}/dev/repo"
REPO_URL = OFFICIAL_REPO_URL
OBTAINIUM_RAW_URL = "https://raw.githubusercontent.com/fossrevive/.github/main/fossrevive-obtainium.json"
NIGHTLY_TAG_RE = re.compile(r"^nightly-", re.IGNORECASE)


def is_nightly_tag(tag: str) -> bool:
    """Return True for Obtainium-only nightly-* tags that must never enter F-Droid repos."""
    return bool(NIGHTLY_TAG_RE.match(str(tag or "").strip()))

CHANNELS_CFG = [
    {
        "id": "official",
        "subdir": "repo",
        "url": OFFICIAL_REPO_URL,
        "repo_name": "FOSSRevive Official Repo",
        "repo_description": "Public Beta & General releases only (no raw dev builds; up to 5 past releases per app).",
        "badge_text": "FR",
        "badge_color": (28, 126, 214),
        "qr_filename": "fdroid-qr.png",
        "include_ephemeral": False,
        "exclude_nightly": True,
        "require_mature_track": True,
        "max_releases_per_app": 5,
        "app_slugs": [
            "fossrevive/madhumangal",
            "fossrevive/madhu-qr",
            "fossrevive/madhu-stt",
            "fossrevive/madhu-toggles",
            "fossrevive/unexpected-next",
        ],
    },
    {
        "id": "dev",
        "subdir": "dev/repo",
        "url": DEV_REPO_URL,
        "repo_name": "FOSSRevive Dev & All-Variants Repo",
        "repo_description": "Dev & pre-release/alpha builds across all 7 FOSSRevive apps (including Madhu Assistant, DB Viewer & Unexpected Keyboard Next).",
        "badge_text": "DEV",
        "badge_color": (124, 58, 237),
        "qr_filename": "fdroid-dev-qr.png",
        "include_ephemeral": True,
        "exclude_nightly": True,
        "require_mature_track": False,
        "exclude_mature_track": True,
        "max_releases_per_app": 5,
        "app_slugs": [
            "fossrevive/madhumangal",
            "fossrevive/madhu-qr",
            "fossrevive/madhu-stt",
            "fossrevive/madhu-toggles",
            "fossrevive/madhu-assistant",
            "fossrevive/madhu-db-viewer",
            "fossrevive/unexpected-next",
        ],
    },
]

APPS_CFG = [
    {
        "slug": "fossrevive/madhumangal",
        "name": "Madhumangal Beta",
        "dev_name": "Madhumangal Dev",
        "fallback_pkg": "io.github.fossrevive.madhumangal.beta",
        "fallback_tag": "v0.2.0-beta.7",
        "prefer_beta": True,
        "badge": "MM",
        "color": (31, 111, 235),
        "categories": ["System", "Writing", "Connectivity"],
        "summary": "Offline-first AI assistant with on-screen OCR, QR scan, and local voice.",
        "description": (
            "Madhumangal is an offline-first, zero-telemetry Android personal assistant built under FOSSRevive.\n\n"
            "Highlights:\n"
            "- Hands-free on-screen OCR and QR scanning via VoiceInteraction, opt-in Accessibility, Shizuku, or MediaProjection.\n"
            "- Modular voice and plugin ecosystem supporting offline Sherpa-ONNX/Vosk STT, calendar/alarm tools, and hybrid local/LAN/cloud LLM routing.\n"
            "- Zero-permission suggestions box (fossrevive@proton.me) and persistent Beta signing for clean in-place updates.\n\n"
            "Track: Beta (early testing - more stable than Dev; wait for v1.0+ Stable for general production use)."
        ),
    },
    {
        "slug": "fossrevive/madhu-qr",
        "name": "Madhu QR",
        "fallback_pkg": "io.github.fossrevive.qr",
        "fallback_tag": "v0.1.0-dev.2",
        "prefer_beta": False,
        "badge": "QR",
        "color": (22, 163, 74),
        "categories": ["System", "Security", "Connectivity"],
        "summary": "Material 3 zero-permission on-screen UPI & QR scanner (no Internet, no Camera).",
        "description": (
            "Madhu QR scans QR and UPI codes directly from your screen or screenshots with zero invasive permissions.\n\n"
            "Highlights:\n"
            "- Material 3 Jetpack Compose UI with dynamic color, 4-pass offline ZXing decoder (incl. dark-mode inverted QR), Photo Picker, and local history.\n"
            "- Zero INTERNET, zero CAMERA, zero STORAGE, and zero AccessibilityService permissions.\n"
            "- Quick Settings tile + Share-sheet (ACTION_SEND) support with optional on-demand Shizuku capture and unsafe URI blocking.\n\n"
            "Track: Dev pre-release (v0.1.x-dev). Persistent Dev signing active from v0.1.0-dev.2 onward."
        ),
    },
    {
        "slug": "fossrevive/madhu-stt",
        "name": "Madhu STT",
        "fallback_pkg": "io.github.fossrevive.stt",
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "STT",
        "color": (147, 51, 234),
        "categories": ["Multimedia", "System", "Writing"],
        "summary": "Shared offline Sherpa-ONNX speech-to-text & speaker diarization plugin.",
        "description": (
            "Madhu STT provides a shared offline voice transcription engine for FOSSRevive apps with zero network access.\n\n"
            "Highlights:\n"
            "- Zero INTERNET permission; imports user-selected ONNX model packs safely via Storage Access Framework with SHA-256 and zip-slip checks.\n"
            "- Bounded 256 KB circular audio ring buffer and idle model-unload arbiter to protect low-RAM Android devices.\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
        ),
    },
    {
        "slug": "fossrevive/madhu-toggles",
        "name": "Madhu Toggles",
        "fallback_pkg": "io.github.fossrevive.toggles",
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "QS",
        "color": (234, 88, 12),
        "categories": ["System", "Theming"],
        "summary": "Custom Quick Settings toggles utility (100% offline, zero Internet).",
        "description": (
            "Madhu Toggles adds lightweight, privacy-respecting Quick Settings utility tiles to Android.\n\n"
            "Highlights:\n"
            "- 100% offline with zero INTERNET permission and zero background telemetry.\n"
            "- Built on FOSSRevive modular contracts and signed with persistent Dev keys for clean updates.\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
        ),
    },
    {
        "slug": "fossrevive/madhu-assistant",
        "name": "Madhu Assistant",
        "fallback_pkg": "io.github.fossrevive.assistant",
        "fallback_tag": "v0.1.0-dev.2",
        "prefer_beta": False,
        "badge": "MA",
        "color": (14, 165, 233),
        "categories": ["System", "Connectivity"],
        "summary": "Material 3 modular multi-assistant & plugin hub (zero Internet).",
        "description": (
            "Madhu Assistant is a zero-INTERNET plugin-host assistant shell that routes voice, screen context, and external assistant slots via Madhu Contract.\n\n"
            "Highlights:\n"
            "- 3-tab Material 3 Command Hub, redesigned bottom VoiceInteraction overlay, voice capture routing, and slot priority reorder.\n"
            "- Strict CallerAuthSpec IPC allowlisting and Android 11+ discovery across FOSSRevive Beta/Dev plugins.\n\n"
            "Track: Dev pre-release (v0.1.x-dev). Persistent Dev signing active from v0.1.0-dev.2 onward."
        ),
    },
    {
        "slug": "fossrevive/madhu-db-viewer",
        "name": "Madhu DataLab",
        "fallback_pkg": "io.github.fossrevive.datalab",
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "DL",
        "color": (217, 119, 6),
        "categories": ["Development", "System"],
        "summary": "Offline embeddings, local training data & microscopic SQLite/Room storage lab.",
        "description": (
            "Madhu DataLab (formerly Madhu DB Viewer) lets developers inspect vector embeddings, local training data, and SQLite/Room databases on-device with zero network permissions.\n\n"
            "Highlights:\n"
            "- 100% offline SAF inspection with zero INTERNET or STORAGE permissions.\n"
            "- Microscopic storage stats, Room schema hashes, and mandatory Tink secret redaction.\n"
            "- Companion developer lab for the FOSSRevive Android ecosystem (io.github.fossrevive.datalab / .dev / .beta).\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
        ),
    },
    {
        "slug": "fossrevive/unexpected-next",
        "name": "Unexpected Keyboard Next",
        "dev_name": "Unexpected Keyboard Next Dev",
        "fallback_pkg": "io.github.fossrevive.keyboard.uk",
        "fallback_tag": "v0.1.0-dev.1",
        "prefer_beta": True,
        "badge": "UK",
        "color": (16, 185, 129),
        "categories": ["Writing", "System"],
        "summary": "Privacy-focused swipe-corner keyboard fork with offline clipboard pins & extras.",
        "description": (
            "Unexpected Keyboard Next is FOSSRevive's maintained fork of Unexpected Keyboard with zero telemetry.\n\n"
            "Highlights:\n"
            "- Corner-swipe symbol entry, customizable layouts, and offline SAF JSON backup/restore for pinned clipboards.\n"
            "- Side-by-side package ID (io.github.fossrevive.keyboard.uk / .dev) that never conflicts with upstream juloo.keyboard2.\n"
            "- Nightly builds (nightly-*) are distributed via Obtainium only and strictly excluded from F-Droid repos.\n\n"
            "Track: Beta/General on /repo and Dev pre-releases on /dev/repo."
        ),
    },
]

APPS_BY_SLUG = {a["slug"]: a for a in APPS_CFG}


def make_badge_icon_png(badge: str, rgb: tuple[int, int, int], out_path: pathlib.Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle([24, 24, 488, 488], radius=108, fill=(*rgb, 255))
    dr.rounded_rectangle([46, 46, 466, 466], radius=90, outline=(255, 255, 255, 95), width=8)
    font = None
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 175 if len(badge) <= 2 else 135)
            break
    if font is None:
        font = ImageFont.load_default()
    bbox = dr.textbbox((0, 0), badge, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    dr.text(((512 - tw) / 2 - bbox[0], (512 - th) / 2 - bbox[1]), badge, fill=(255, 255, 255, 255), font=font)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)


def extract_or_generate_icon(apk_path: pathlib.Path, aapt_icons: list[str], badge: str, rgb: tuple[int, int, int], out_path: pathlib.Path) -> str:
    from PIL import Image

    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = set(zf.namelist())
            candidates = [p for p in aapt_icons if p in names and p.lower().endswith((".png", ".webp"))]
            if not candidates:
                raster = [n for n in names if "ic_launcher" in n.lower() and n.lower().endswith((".png", ".webp")) and not any(x in n.lower() for x in ("foreground", "background", "monochrome"))]
                rank = {"xxxhdpi": 0, "xxhdpi": 1, "xhdpi": 2, "hdpi": 3, "mdpi": 4}
                raster.sort(key=lambda n: (min((v for k, v in rank.items() if k in n.lower()), default=5), -zf.getinfo(n).file_size))
                candidates = raster
            for cand in candidates:
                with Image.open(io.BytesIO(zf.read(cand))) as im:
                    im.convert("RGBA").save(out_path, format="PNG", optimize=True)
                return f"apk:{cand}"
    except Exception as exc:
        print(f"WARN_ICON_EXTRACT[{apk_path.name}]: {exc!r}", flush=True)
    make_badge_icon_png(badge, rgb, out_path)
    return f"generated:{badge}"


def write_app_metadata(meta_dir: pathlib.Path, pkg_id: str, app: dict, apk_path: pathlib.Path, aapt_icons: list[str]) -> str:
    meta_dir.mkdir(parents=True, exist_ok=True)
    display_name = app["dev_name"] if pkg_id.endswith(".dev") and app.get("dev_name") else app["name"]
    cats_yaml = "\n".join(f"  - {c}" for c in app["categories"])
    desc_indented = "\n".join(("  " + ln if ln else "") for ln in app["description"].splitlines())
    yml_txt = (
        f"Categories:\n{cats_yaml}\nLicense: AGPL-3.0-or-later\nAuthorName: FOSSRevive\nAuthorEmail: fossrevive@proton.me\n"
        f"WebSite: https://github.com/fossrevive\nSourceCode: https://github.com/{app['slug']}\n"
        f"IssueTracker: https://github.com/{app['slug']}/issues\nName: {display_name}\nAutoName: {display_name}\n"
        f"Summary: {app['summary']}\nDescription: |\n{desc_indented}\n"
    )
    (meta_dir / f"{pkg_id}.yml").write_text(yml_txt, encoding="utf-8")
    fl_dir = meta_dir / pkg_id / "en-US"
    fl_dir.mkdir(parents=True, exist_ok=True)
    (fl_dir / "title.txt").write_text(display_name + "\n", encoding="utf-8")
    (fl_dir / "short_description.txt").write_text(app["summary"][:80] + "\n", encoding="utf-8")
    (fl_dir / "full_description.txt").write_text(app["description"] + "\n", encoding="utf-8")
    return extract_or_generate_icon(apk_path, aapt_icons, app["badge"], app["color"], fl_dir / "icon.png")


def render_index_html(channels_built: list[dict], fp_spaced: str, obtainium_deep_uri: str) -> str:
    official = next((c for c in channels_built if c["id"] == "official"), channels_built[0])
    dev = next((c for c in channels_built if c["id"] == "dev"), official)
    seen_pkgs = set()
    all_apps = []
    for _a in list(official["apps"]) + list(dev["apps"]):
        if _a["pkg_id"] not in seen_pkgs:
            seen_pkgs.add(_a["pkg_id"])
            all_apps.append(_a)
    official_pkgs = {a["pkg_id"] for a in official["apps"]}
    rows_html = []
    for d in all_apps:
        dev_pkgs = {a["pkg_id"] for a in dev["apps"]}
        ch_badge = (
            "Official (/repo) + Dev (/dev/repo)" if (d["pkg_id"] in official_pkgs and d["pkg_id"] in dev_pkgs)
            else ("Official Channel Only (/repo)" if d["pkg_id"] in official_pkgs else "Dev Channel Only (/dev/repo)")
        )
        tags_disp = ", ".join(f"<code>{html.escape(t)}</code>" for t in d.get("tags", [d["tag"]]))
        rows_html.append(
            f"<tr><td><strong>{html.escape(d['name'])}</strong><br><small>{html.escape(d['summary'])}</small></td>"
            f"<td><code>{html.escape(d['pkg_id'])}</code></td><td>{html.escape(ch_badge)}<br><small>{tags_disp} ({d['versions_count']} ver)</small></td>"
            f"<td><a href='https://github.com/{html.escape(d['slug'])}/releases'>Releases</a></td></tr>"
        )
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '  <title>FOSSRevive — Maturity-Gated F-Droid Repo &amp; Obtainium Setup</title>\n  <style>\n'
        '    :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#2f81f7; --green:#238636; --purple:#7c3aed; }\n'
        '    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }\n'
        '    .wrap { max-width:920px; margin:0 auto; padding:24px 16px 48px; }\n'
        '    .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:18px; }\n'
        '    .grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:16px; margin-bottom:18px; }\n'
        '    .grid2 .card { margin-bottom:0; }\n'
        '    .pill { display:inline-block; font-size:0.78rem; font-weight:700; padding:3px 9px; border-radius:999px; margin-bottom:8px; }\n'
        '    .pill.pub { background:#122d1e; color:#56d364; border:1px solid #238636; } .pill.dev { background:#23163a; color:#c4b5fd; border:1px solid #7c3aed; }\n'
        '    h1 { margin:0 0 6px; font-size:1.7rem; } h2 { margin:0 0 10px; font-size:1.22rem; } .muted { color:var(--muted); }\n'
        '    .cta-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:12px 0; }\n'
        '    .btn { display:inline-block; background:var(--green); color:#fff; text-decoration:none; font-weight:600; padding:10px 15px; border-radius:10px; }\n'
        '    .btn.dev { background:var(--purple); } .btn.alt { background:var(--accent); } .btn.ghost { background:#21262d; border:1px solid var(--border); color:var(--text); }\n'
        '    .qr-wrap { display:flex; flex-wrap:wrap; gap:14px; align-items:center; margin-top:12px; }\n'
        '    .qr-wrap img { width:156px; height:156px; background:#fff; padding:6px; border-radius:10px; }\n'
        '    code { background:#0b0f14; border:1px solid var(--border); padding:2px 6px; border-radius:6px; font-size:0.86em; word-break:break-all; }\n'
        '    table { width:100%; border-collapse:collapse; margin-top:8px; } th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--border); vertical-align:top; }\n'
        '    a { color:#58a6ff; } ol, ul { padding-left:20px; }\n  </style>\n</head>\n<body>\n  <div class="wrap">\n'
        '    <div class="card" id="top">\n      <h1>FOSSRevive Maturity-Gated F-Droid Repository</h1>\n'
        '      <p class="muted">Official (<code>/repo</code>) carries public Beta &amp; General releases only; Dev (<code>/dev/repo</code>) carries dev &amp; pre-release/alpha builds across all 7 apps, with up to 5 past releases per app.</p>\n'
        '      <div class="cta-row"><a class="btn alt" href="#obtainium">Obtainium 1-Tap Setup</a><a class="btn ghost" href="#channels-guide">How to Add &amp; Switch Channels</a><a class="btn ghost" href="https://github.com/fossrevive">GitHub Release Hub</a><a class="btn ghost" href="https://t.me/fossrevive/3">Telegram Releases</a></div>\n'
        '    </div>\n    <div class="grid2" id="fdroid">\n'
        '      <div class="card" id="official-channel">\n        <span class="pill pub">CHANNEL 1 · BETA &amp; GENERAL (/repo)</span>\n'
        f'        <h2>{html.escape(official["repo_name"])} ({len(official["apps"])} Apps)</h2>\n'
        '        <p class="muted">Public Beta &amp; General releases only — zero raw dev duplicate entries when Dev Repo is also enabled.</p>\n'
        f'        <div class="cta-row"><a class="btn" href="{html.escape(official["add_uri"], quote=True)}">+ Add Official Repo</a></div>\n'
        f'        <div class="qr-wrap"><img src="{html.escape(official["qr_filename"], quote=True)}" alt="Official F-Droid QR" /><div><p><strong>Repo URL:</strong><br><code>{html.escape(official["url"])}</code></p><p><strong>Fingerprint (SHA-256):</strong><br><code>{fp_spaced}</code></p></div></div>\n'
        '      </div>\n      <div class="card" id="dev-channel">\n        <span class="pill dev">CHANNEL 2 · DEV &amp; ALPHA (/dev/repo)</span>\n'
        f'        <h2>{html.escape(dev["repo_name"])} ({len(dev["apps"])} Apps)</h2>\n'
        '        <p class="muted">Dev &amp; pre-release/alpha builds across all 7 apps (incl. Madhu Assistant, DB Viewer &amp; Unexpected Keyboard Next) + past release history.</p>\n'
        f'        <div class="cta-row"><a class="btn dev" href="{html.escape(dev["add_uri"], quote=True)}">+ Add Dev Repo</a></div>\n'
        f'        <div class="qr-wrap"><img src="{html.escape(dev["qr_filename"], quote=True)}" alt="Dev F-Droid QR" /><div><p><strong>Repo URL:</strong><br><code>{html.escape(dev["url"])}</code></p><p><strong>Fingerprint (SHA-256):</strong><br><code>{fp_spaced}</code></p></div></div>\n'
        '      </div>\n    </div>\n'
        '    <div class="card" id="channels-guide">\n      <h2>How to Add Channels, View Past Releases &amp; Switch Builds</h2>\n'
        '      <ol><li><strong>Add a Channel (1-Tap or Manual):</strong> Tap <em>+ Add Official Repo</em> (<code>/repo</code>) or <em>+ Add Dev Repo</em> (<code>/dev/repo</code>) above (or paste Repo URL + Fingerprint into <strong>Neo Store / F-Droid / Droid-ify &rarr; Repositories &rarr; +</strong>), then pull down to refresh.</li>\n'
        '      <li><strong>Maturity Separation Without Dev Duplicates:</strong> <code>/repo</code> serves Beta &amp; General releases only, while <code>/dev/repo</code> serves <code>dev</code> &amp; pre-release/alpha builds — enabling both together adds dev/all-variant builds without duplicating <code>0.1.x-dev</code> rows.</li>\n'
        '      <li><strong>Past Releases &amp; Rollback:</strong> Open any app &rarr; scroll to <strong>Releases</strong> to see up to 5 past indexed versions and install or roll back cleanly.</li>\n'
        '      <li><strong>One-Time Upgrade Note (v0.1.0-dev.1 &rarr; v0.1.0-dev.2+):</strong> The initial <code>v0.1.0-dev.1</code> build of Madhu QR / Assistant used a temporary debug cert. Uninstall <code>dev.1</code> once before installing persistent-signed <code>0.1.0-dev.2</code>; all future updates upgrade in-place.</li></ol>\n'
        '    </div>\n    <div class="card" id="obtainium">\n      <h2>Obtainium — 1-Tap Setup &amp; JSON Download</h2>\n'
        f'      <div class="cta-row"><a class="btn alt" href="{html.escape(obtainium_deep_uri, quote=True)}">+ Open in Obtainium (All 7 Apps)</a><a class="btn ghost" href="fossrevive-obtainium.json" download="fossrevive-obtainium.json">Download fossrevive-obtainium.json</a><a class="btn ghost" href="https://github.com/ImranR98/Obtainium/releases">Get Obtainium</a></div>\n'
        '      <ol><li><strong>Fastest (Obtainium installed):</strong> Tap <em>+ Open in Obtainium (All 7 Apps)</em> and confirm import.</li><li><strong>Manual JSON Import:</strong> Tap <em>Download fossrevive-obtainium.json</em>, then open <strong>Obtainium</strong> &rarr; <em>Import/Export</em> &rarr; <em>Obtainium Import</em> and pick the downloaded file.</li></ol>\n'
        '    </div>\n    <div class="card" id="apps">\n'
        f'      <h2>Indexed Apps &amp; Channels ({len(all_apps)} Packages)</h2><table><thead><tr><th>App</th><th>Package ID</th><th>Channels &amp; Versions</th><th>Releases</th></tr></thead><tbody>{"".join(rows_html)}</tbody></table>\n'
        '    </div>\n    <div class="card" id="tracks"><h2>Release Tracks &amp; ABI Guide</h2><ul>\n'
        '      <li><strong>General / Stable (<code>v1.0+</code>):</strong> Go-to for all general users (<code>/repo</code>, upcoming).</li>\n'
        '      <li><strong>Beta (<code>v0.2.x-beta</code>):</strong> Early public testing release — more stable than Dev/Alpha (<code>/repo</code> &amp; <code>/dev/repo</code>).</li>\n'
        '      <li><strong>Dev / Alpha (<code>v0.1.x-dev</code> &amp; pre-releases):</strong> Rolling development &amp; early builds (<code>/dev/repo</code>).</li>\n'
        '      <li><strong>ABI Tip:</strong> F-Droid &amp; Obtainium select the right ABI automatically (<code>arm64-v8a</code> for 95%+ of phones).</li>\n'
        '    </ul><p><strong>Feedback:</strong> <a href="mailto:fossrevive@proton.me">fossrevive@proton.me</a></p></div>\n  </div>\n</body>\n</html>\n'
    )
