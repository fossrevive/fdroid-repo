"""App catalog, icon/Fastlane metadata writers, and HTML page renderer for FOSSRevive F-Droid."""
from __future__ import annotations

import html
import io
import os
import pathlib
import zipfile

REPO_URL = "https://fossrevive.github.io/fdroid-repo/repo"
OBTAINIUM_RAW_URL = "https://raw.githubusercontent.com/fossrevive/.github/main/fossrevive-obtainium.json"

APPS_CFG = [
    {
        "slug": "fossrevive/madhumangal",
        "name": "Madhumangal Beta",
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
            "Track: Beta (early testing — more stable than Dev; wait for v1.0+ Stable for general production use)."
        ),
    },
    {
        "slug": "fossrevive/madhu-qr",
        "name": "Madhu QR",
        "fallback_pkg": "io.github.fossrevive.qr",
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "QR",
        "color": (22, 163, 74),
        "categories": ["System", "Security", "Connectivity"],
        "summary": "Zero-permission on-screen UPI & QR scanner (no Internet, no Camera).",
        "description": (
            "Madhu QR scans QR and UPI codes directly from your screen or shared images with zero invasive permissions.\n\n"
            "Highlights:\n"
            "- Zero INTERNET, zero CAMERA, zero STORAGE, and zero AccessibilityService permissions.\n"
            "- Quick Settings tile + Share-sheet (ACTION_SEND) support with optional on-demand Shizuku capture.\n"
            "- Pure-Kotlin offline payload sanitizer classifying UPI, HTTPS, Wi-Fi, mailto, tel, and geo while blocking unsafe URI schemes.\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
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
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "MA",
        "color": (14, 165, 233),
        "categories": ["System", "Connectivity"],
        "summary": "Modular plugin-host assistant shell binding FOSSRevive plugins offline.",
        "description": (
            "Madhu Assistant is a minimal, zero-INTERNET plugin-host shell that discovers and binds external FOSSRevive plugin APKs via Madhu Contract.\n\n"
            "Highlights:\n"
            "- Strict CallerAuthSpec IPC allowlisting across standalone FOSSRevive plugins.\n"
            "- Zero telemetry, offline-only execution.\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
        ),
    },
    {
        "slug": "fossrevive/madhu-db-viewer",
        "name": "Madhu DB Viewer",
        "fallback_pkg": "io.github.fossrevive.dbviewer",
        "fallback_tag": "v0.1.0-dev",
        "prefer_beta": False,
        "badge": "DB",
        "color": (217, 119, 6),
        "categories": ["Development", "System"],
        "summary": "Offline SQLite & Room developer database inspector (zero Internet).",
        "description": (
            "Madhu DB Viewer lets developers inspect local SQLite and Room databases on-device with zero network permissions.\n\n"
            "Highlights:\n"
            "- 100% offline inspection with zero INTERNET permission.\n"
            "- Companion developer tool for the FOSSRevive Android ecosystem.\n\n"
            "Track: Dev pre-release (v0.1.x-dev)."
        ),
    },
]


def make_badge_icon_png(badge: str, rgb: tuple[int, int, int], out_path: pathlib.Path) -> None:
    """Render a crisp 512x512 PNG icon when an APK only ships XML adaptive icons."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle([24, 24, 488, 488], radius=108, fill=(*rgb, 255))
    dr.rounded_rectangle([46, 46, 466, 466], radius=90, outline=(255, 255, 255, 95), width=8)
    font = None
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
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


def extract_or_generate_icon(
    apk_path: pathlib.Path, aapt_icons: list[str], badge: str, rgb: tuple[int, int, int], out_path: pathlib.Path
) -> str:
    """Extract highest-res raster PNG/WebP icon from APK; fallback to crisp branded 512x512 PNG."""
    from PIL import Image
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(apk_path, "r") as zf:
            names = set(zf.namelist())
            candidates = [p for p in aapt_icons if p in names and p.lower().endswith((".png", ".webp"))]
            if not candidates:
                raster = [
                    n for n in names
                    if "ic_launcher" in n.lower() and n.lower().endswith((".png", ".webp"))
                    and not any(x in n.lower() for x in ("foreground", "background", "monochrome"))
                ]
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
    """Write both F-Droid YAML metadata and Fastlane en-US metadata + icon.png."""
    meta_dir.mkdir(parents=True, exist_ok=True)
    cats_yaml = "\n".join(f"  - {c}" for c in app["categories"])
    desc_indented = "\n".join(("  " + ln if ln else "") for ln in app["description"].splitlines())
    yml_txt = (
        f"Categories:\n{cats_yaml}\n"
        "License: AGPL-3.0-or-later\n"
        "AuthorName: FOSSRevive\n"
        "AuthorEmail: fossrevive@proton.me\n"
        "WebSite: https://github.com/fossrevive\n"
        f"SourceCode: https://github.com/{app['slug']}\n"
        f"IssueTracker: https://github.com/{app['slug']}/issues\n"
        f"Name: {app['name']}\n"
        f"AutoName: {app['name']}\n"
        f"Summary: {app['summary']}\n"
        f"Description: |\n{desc_indented}\n"
    )
    (meta_dir / f"{pkg_id}.yml").write_text(yml_txt, encoding="utf-8")

    fl_dir = meta_dir / pkg_id / "en-US"
    fl_dir.mkdir(parents=True, exist_ok=True)
    (fl_dir / "title.txt").write_text(app["name"] + "\n", encoding="utf-8")
    (fl_dir / "short_description.txt").write_text(app["summary"][:80] + "\n", encoding="utf-8")
    (fl_dir / "full_description.txt").write_text(app["description"] + "\n", encoding="utf-8")
    return extract_or_generate_icon(apk_path, aapt_icons, app["badge"], app["color"], fl_dir / "icon.png")


def render_index_html(add_uri: str, fp_spaced: str, downloaded: list[dict], obtainium_deep_uri: str) -> str:
    rows_html = [
        f"<tr><td><strong>{html.escape(d['name'])}</strong><br><small>{html.escape(d['summary'])}</small></td>"
        f"<td><code>{html.escape(d['pkg_id'])}</code></td>"
        f"<td><code>{html.escape(d['tag'])}</code> ({d['apk_count']} APK{'s' if d['apk_count'] != 1 else ''})</td>"
        f"<td><a href='https://github.com/{html.escape(d['slug'])}/releases'>Releases</a></td></tr>"
        for d in downloaded
    ]
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        '  <title>FOSSRevive — F-Droid Repo &amp; Obtainium Setup</title>\n  <style>\n'
        '    :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#2f81f7; --green:#238636; }\n'
        '    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }\n'
        '    .wrap { max-width:860px; margin:0 auto; padding:24px 16px 48px; }\n'
        '    .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:18px; }\n'
        '    h1 { margin:0 0 6px; font-size:1.7rem; } h2 { margin:0 0 10px; font-size:1.25rem; } .muted { color:var(--muted); }\n'
        '    .cta-row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin:14px 0; }\n'
        '    .btn { display:inline-block; background:var(--green); color:#fff; text-decoration:none; font-weight:600; padding:11px 16px; border-radius:10px; }\n'
        '    .btn.alt { background:var(--accent); } .btn.ghost { background:#21262d; border:1px solid var(--border); color:var(--text); }\n'
        '    .qr-wrap { display:flex; flex-wrap:wrap; gap:18px; align-items:center; margin-top:12px; }\n'
        '    .qr-wrap img { width:184px; height:184px; background:#fff; padding:8px; border-radius:10px; }\n'
        '    code { background:#0b0f14; border:1px solid var(--border); padding:2px 6px; border-radius:6px; font-size:0.88em; word-break:break-all; }\n'
        '    table { width:100%; border-collapse:collapse; margin-top:8px; }\n'
        '    th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--border); vertical-align:top; }\n'
        '    a { color:#58a6ff; } ol, ul { padding-left:20px; }\n  </style>\n</head>\n<body>\n  <div class="wrap">\n'
        '    <div class="card" id="fdroid">\n      <h1>FOSSRevive F-Droid Repository</h1>\n'
        '      <p class="muted">Offline-first, zero-telemetry open-source Android ecosystem. Install &amp; auto-update all 6 apps with F-Droid, Neo Store, Droid-ify, or Obtainium.</p>\n'
        '      <div class="cta-row">\n'
        f'        <a class="btn" href="{html.escape(add_uri, quote=True)}">+ Add to F-Droid / Neo Store</a>\n'
        '        <a class="btn alt" href="#obtainium">Obtainium Setup &amp; Download</a>\n'
        '        <a class="btn ghost" href="https://github.com/fossrevive">GitHub Release Hub</a>\n'
        '        <a class="btn ghost" href="https://t.me/fossrevive/3">Telegram Releases</a>\n      </div>\n'
        '      <div class="qr-wrap"><img src="fdroid-qr.png" alt="Scan to add FOSSRevive F-Droid repository" /><div>\n'
        f'        <p><strong>Repo URL:</strong><br><code>{REPO_URL}</code></p>\n'
        f'        <p><strong>Signing Fingerprint (SHA-256):</strong><br><code>{fp_spaced}</code></p>\n'
        '        <p class="muted">On Android, tap the green button above or scan the QR code inside F-Droid / Neo Store / Droid-ify.</p>\n'
        '      </div></div>\n    </div>\n'
        '    <div class="card" id="obtainium">\n      <h2>Obtainium — 1-Tap Setup &amp; JSON Download</h2>\n'
        '      <div class="cta-row">\n'
        f'        <a class="btn alt" href="{html.escape(obtainium_deep_uri, quote=True)}">+ Open in Obtainium (All 6 Apps)</a>\n'
        '        <a class="btn ghost" href="fossrevive-obtainium.json" download="fossrevive-obtainium.json">Download fossrevive-obtainium.json</a>\n'
        '        <a class="btn ghost" href="https://github.com/ImranR98/Obtainium/releases">Get Obtainium</a>\n      </div>\n'
        '      <ol><li><strong>Fastest (Obtainium installed):</strong> Tap <em>+ Open in Obtainium (All 6 Apps)</em> and confirm import.</li>\n'
        '      <li><strong>Manual JSON Import:</strong> Tap <em>Download fossrevive-obtainium.json</em>, then open <strong>Obtainium</strong> &rarr; <em>Import/Export</em> &rarr; <em>Obtainium Import</em>.</li></ol>\n'
        '    </div>\n    <div class="card" id="apps">\n'
        f'      <h2>Indexed Apps ({len(downloaded)} Apps)</h2>\n'
        '      <table><thead><tr><th>App</th><th>Package ID</th><th>Track</th><th>Releases</th></tr></thead>\n'
        f'      <tbody>{"".join(rows_html)}</tbody></table>\n    </div>\n'
        '    <div class="card" id="tracks"><h2>Release Tracks &amp; ABI Guide</h2><ul>\n'
        '      <li><strong>Stable (<code>v1.0+</code>):</strong> Go-to for all general users (upcoming, not yet released).</li>\n'
        '      <li><strong>Beta (<code>v0.2.x-beta</code>):</strong> Early release for testers &mdash; more stable than Dev, not for all users.</li>\n'
        '      <li><strong>Dev (<code>v0.1.x-dev</code>):</strong> Rolling development snapshots for companion apps.</li>\n'
        '      <li><strong>ABI Tip:</strong> F-Droid &amp; Obtainium select the right ABI automatically (<code>arm64-v8a</code> for 95%+ of phones).</li>\n'
        '    </ul><p><strong>Feedback:</strong> <a href="mailto:fossrevive@proton.me">fossrevive@proton.me</a></p></div>\n'
        '  </div>\n</body>\n</html>\n'
    )
