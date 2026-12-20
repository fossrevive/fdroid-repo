import pathlib
import sys
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_fdroid_repo as builder
import fdroid_catalog as cat


def _make_release(tag: str, *, prerelease: bool, draft: bool = False) -> dict:
    return {
        "tag_name": tag,
        "prerelease": prerelease,
        "draft": draft,
        "assets": [{"name": f"app-{tag}.apk", "browser_download_url": f"https://example.invalid/{tag}.apk"}],
    }


class TestFdroidNightlyFilter(unittest.TestCase):
    def setUp(self) -> None:
        self.official_ch = next(c for c in cat.CHANNELS_CFG if c["id"] == "official")
        self.dev_ch = next(c for c in cat.CHANNELS_CFG if c["id"] == "dev")
        self.releases = [
            _make_release("nightly-123", prerelease=True),
            _make_release("NIGHTLY-456", prerelease=True),
            _make_release("nightly-beta-1", prerelease=False),
            _make_release("v0.1.0-dev.5", prerelease=True),
            _make_release("v0.1.0-beta.1", prerelease=True),
            _make_release("v1.0.0", prerelease=False),
            _make_release("dev-20261219-0101", prerelease=True),
        ]

    def test_is_nightly_tag(self) -> None:
        self.assertTrue(cat.is_nightly_tag("nightly-123"))
        self.assertTrue(cat.is_nightly_tag("NIGHTLY-456"))
        self.assertTrue(cat.is_nightly_tag(" nightly-20261219-01 "))
        self.assertTrue(cat.is_nightly_tag("nightly-beta-1"))
        self.assertFalse(cat.is_nightly_tag("v0.1.0-dev.5"))
        self.assertFalse(cat.is_nightly_tag("v0.1.0-beta.1"))
        self.assertFalse(cat.is_nightly_tag("v1.0.0"))
        self.assertFalse(cat.is_nightly_tag("dev-20261219-0101"))

    def test_is_mature_release_blocks_nightly_even_with_beta_or_non_prerelease(self) -> None:
        self.assertFalse(builder.is_mature_release(_make_release("nightly-123", prerelease=True)))
        self.assertFalse(builder.is_mature_release(_make_release("nightly-beta-1", prerelease=False)))
        self.assertFalse(builder.is_mature_release(_make_release("v0.1.0-dev.5", prerelease=True)))
        self.assertTrue(builder.is_mature_release(_make_release("v0.1.0-beta.1", prerelease=True)))
        self.assertTrue(builder.is_mature_release(_make_release("v1.0.0", prerelease=False)))

    def test_channels_cfg_marks_exclude_nightly(self) -> None:
        self.assertTrue(self.official_ch.get("exclude_nightly"))
        self.assertTrue(self.dev_ch.get("exclude_nightly"))

    def test_official_repo_includes_beta_and_stable_only_and_excludes_nightly(self) -> None:
        selected = builder.select_releases(
            self.releases,
            prefer_beta=True,
            include_ephemeral=bool(self.official_ch["include_ephemeral"]),
            require_mature_track=bool(self.official_ch.get("require_mature_track", False)),
            exclude_mature_track=bool(self.official_ch.get("exclude_mature_track", False)),
            max_releases=10,
        )
        tags = [r["tag_name"] for r in selected]
        self.assertEqual(tags, ["v1.0.0", "v0.1.0-beta.1"])
        self.assertNotIn("nightly-123", tags)
        self.assertNotIn("NIGHTLY-456", tags)
        self.assertNotIn("nightly-beta-1", tags)
        self.assertNotIn("v0.1.0-dev.5", tags)
        self.assertNotIn("dev-20261219-0101", tags)

    def test_dev_repo_includes_dev_and_excludes_nightly_and_mature(self) -> None:
        selected = builder.select_releases(
            self.releases,
            prefer_beta=False,
            include_ephemeral=bool(self.dev_ch["include_ephemeral"]),
            require_mature_track=bool(self.dev_ch.get("require_mature_track", False)),
            exclude_mature_track=bool(self.dev_ch.get("exclude_mature_track", False)),
            max_releases=10,
        )
        tags = [r["tag_name"] for r in selected]
        self.assertEqual(tags, ["v0.1.0-dev.5", "dev-20261219-0101"])
        self.assertNotIn("nightly-123", tags)
        self.assertNotIn("NIGHTLY-456", tags)
        self.assertNotIn("nightly-beta-1", tags)
        self.assertNotIn("v0.1.0-beta.1", tags)
        self.assertNotIn("v1.0.0", tags)

    def test_unexpected_next_registered_and_excludes_nightly(self) -> None:
        slug = "fossrevive/unexpected-next"
        self.assertIn(slug, cat.APPS_BY_SLUG)
        self.assertIn(slug, self.official_ch["app_slugs"])
        self.assertIn(slug, self.dev_ch["app_slugs"])
        app = cat.APPS_BY_SLUG[slug]
        self.assertEqual(app["fallback_pkg"], "io.github.fossrevive.keyboard.uk")
        datalab = cat.APPS_BY_SLUG["fossrevive/madhu-db-viewer"]
        self.assertEqual(datalab["fallback_pkg"], "io.github.fossrevive.datalab")
        self.assertEqual(datalab["name"], "Madhu DataLab")
        off_sel = builder.select_releases(
            self.releases,
            prefer_beta=bool(app["prefer_beta"]),
            include_ephemeral=bool(self.official_ch["include_ephemeral"]),
            require_mature_track=bool(self.official_ch.get("require_mature_track", False)),
            exclude_mature_track=bool(self.official_ch.get("exclude_mature_track", False)),
            max_releases=10,
        )
        dev_sel = builder.select_releases(
            self.releases,
            prefer_beta=bool(app["prefer_beta"]),
            include_ephemeral=bool(self.dev_ch["include_ephemeral"]),
            require_mature_track=bool(self.dev_ch.get("require_mature_track", False)),
            exclude_mature_track=bool(self.dev_ch.get("exclude_mature_track", False)),
            max_releases=10,
        )
        for sel in (off_sel, dev_sel):
            tags = [r["tag_name"] for r in sel]
            self.assertNotIn("nightly-123", tags)
            self.assertNotIn("NIGHTLY-456", tags)
            self.assertNotIn("nightly-beta-1", tags)


if __name__ == "__main__":
    unittest.main()
