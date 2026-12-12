"""Tests for scripts/check.py and scripts/bump.py. Nothing here names a Teme release, so a move to a new one never
breaks them.

  python3 -m unittest discover -s tests
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bump  # noqa: E402
import check  # noqa: E402

DIGEST = "sha256:" + "a" * 64
META = json.loads((ROOT / "meta.json").read_text(encoding="utf-8"))
IMAGE = f"{META['teme']['image']}:{META['teme']['version']}@{META['teme']['digest']}"


def copy_of_repository() -> Path:
    """The files the scripts read, in a folder of their own."""
    root = Path(tempfile.mkdtemp())
    for name in ("meta.json", "README.md", "CHANGELOG.md"):
        shutil.copy(ROOT / name, root / name)
    shutil.copy(ROOT / "compose.yml", root / "compose.yml")
    return root


def problems_in(root: Path) -> list:
    """What check.py finds in a copy of the repository."""
    saved = (check.ROOT, check.META, check.README, check.CHANGELOG)
    check.ROOT, check.META = root, root / "meta.json"
    check.README, check.CHANGELOG = root / "README.md", root / "CHANGELOG.md"
    check.problems.clear()
    try:
        check.main([])
        return list(check.problems)
    finally:
        check.ROOT, check.META, check.README, check.CHANGELOG = saved
        check.problems.clear()


class CheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = copy_of_repository()
        self.compose = self.root / "compose.yml"

    def tearDown(self) -> None:
        shutil.rmtree(self.root)

    def change(self, old: str, new: str, path: Path | None = None) -> None:
        path = path or self.compose
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def assertProblem(self, words: str) -> None:
        found = problems_in(self.root)
        self.assertTrue(any(words in sentence for sentence in found), f"no problem with {words!r} in {found}")

    def test_the_installer_as_it_is_passes(self) -> None:
        self.assertEqual([], problems_in(self.root))

    def test_a_key_stackstead_refuses_fails(self) -> None:
        self.change("        stop_grace_period: 30s\n", "        stop_grace_period: 30s\n        env_file: .env\n")
        self.assertProblem("env_file makes Stackstead refuse the file")

    def test_a_key_this_file_doesnt_use_fails(self) -> None:
        self.change("        stop_grace_period: 30s\n", "        stop_grace_period: 30s\n        init: true\n")
        self.assertProblem("init is not one this file uses")

    def test_web_must_come_first(self) -> None:
        text = self.compose.read_text(encoding="utf-8")
        web = text.index("    web:\n")
        worker = text.index("    # The default queue")
        self.compose.write_text(text[:web] + text[worker:text.index("    # The long jobs")] + text[web:worker] + text[text.index("    # The long jobs"):], encoding="utf-8")
        self.assertProblem("web must be the file's first service")

    def test_another_required_variable_fails(self) -> None:
        self.change("PAGE_CACHE_DRIVER: static\n    TEME_EXTENSIONS_PATH", "PAGE_CACHE_DRIVER: ${PAGE_CACHE_DRIVER}\n    TEME_EXTENSIONS_PATH")
        self.assertProblem("${PAGE_CACHE_DRIVER}")

    def test_a_part_without_the_digest_fails(self) -> None:
        self.change(f"image: {IMAGE}\n", f"image: {IMAGE.split('@')[0]}\n")
        self.assertProblem("the release and digest meta.json names")

    def test_a_part_not_linked_to_the_database_fails(self) -> None:
        self.change("        depends_on: [database]\n", "")
        self.assertProblem("must depend on database alone")

    def test_a_part_with_its_own_login_fails(self) -> None:
        self.change("    PGCONNECT_TIMEOUT: '3'\n", "    PGCONNECT_TIMEOUT: '3'\n    DB_USERNAME: teme\n")
        self.assertProblem("must not set DB_USERNAME")

    def test_a_site_part_that_writes_extensions_fails(self) -> None:
        self.change("extensions:/var/teme/extensions:ro", "extensions:/var/teme/extensions")
        self.assertProblem("extensions read-only")

    def test_an_installer_with_the_bucket_key_fails(self) -> None:
        self.change("            MEDIA_BUCKET_SECRET_ACCESS_KEY: ''\n", "            MEDIA_BUCKET_SECRET_ACCESS_KEY: ${MEDIA_BUCKET_SECRET_ACCESS_KEY:-}\n")
        self.assertProblem("The installer's environment must be exactly")

    def test_an_installer_as_the_site_user_fails(self) -> None:
        self.change("        user: '9990:9990'\n", "")
        self.assertProblem("its own user, 9990:9990")

    def test_a_scheduler_with_several_copies_fails(self) -> None:
        self.change("            one-copy-at-a-time: true\n", "")
        self.assertProblem("scheduler's x-stackstead")

    def test_a_published_port_fails(self) -> None:
        self.change("        expose:\n            - '8080'\n", "        ports:\n            - '8080:8080'\n")
        self.assertProblem("must publish no port")

    def test_a_localhost_value_fails(self) -> None:
        self.change("PAGE_CACHE_DRIVER: static\n    TEME_EXTENSIONS_PATH", "PAGE_CACHE_DRIVER: static\n    REDIS_HOST: localhost\n    TEME_EXTENSIONS_PATH")
        self.assertProblem("No localhost address")

    def test_a_database_that_isnt_postgresql_18_fails(self) -> None:
        self.change("image: postgres:18\n", "image: postgres:17\n")
        self.assertProblem("database must be image postgres:18")

    def test_the_updater_speaks_to_stackstead(self) -> None:
        text = self.compose.read_text(encoding="utf-8")
        self.assertIn("    updater:\n", text)
        self.assertIn("command: ['php', 'artisan', 'teme:updater']", text)
        self.assertIn("TEME_UPDATER_PLATFORM: stackstead", text)
        self.assertIn("TEME_STACKSTEAD_URL: ${STACKSTEAD_PANEL_URL}\n", text)

    def test_an_updater_removed_fails(self) -> None:
        text = self.compose.read_text(encoding="utf-8")
        start, end = text.index("    # Carries out an update"), text.index("    # Offered as a PostgreSQL 18")
        self.compose.write_text(text[:start] + text[end:], encoding="utf-8")
        self.assertProblem("The file must have exactly")

    def test_an_updater_for_another_platform_fails(self) -> None:
        self.change("TEME_UPDATER_PLATFORM: stackstead", "TEME_UPDATER_PLATFORM: dokploy")
        self.assertProblem("The updater's environment must be exactly")

    def test_an_updater_without_the_panel_address_fails(self) -> None:
        self.change("            TEME_STACKSTEAD_URL: ${STACKSTEAD_PANEL_URL}\n", "")
        self.assertProblem("The updater's environment must be exactly")

    def test_a_panel_address_to_type_fails(self) -> None:
        # Stackstead gives the panel's address as STACKSTEAD_PANEL_URL: a variable of the updater's own would make
        # Add an app ask for it again.
        self.change("TEME_STACKSTEAD_URL: ${STACKSTEAD_PANEL_URL}", "TEME_STACKSTEAD_URL: ${TEME_STACKSTEAD_URL:?set it}")
        self.assertProblem("The updater's environment must be exactly")

    def test_a_deploy_token_written_into_the_updater_fails(self) -> None:
        self.change("            TEME_UPDATER_PLATFORM: stackstead\n", "            TEME_UPDATER_PLATFORM: stackstead\n            TEME_STACKSTEAD_TOKEN: ${TEME_STACKSTEAD_TOKEN}\n")
        self.assertProblem("must not give TEME_STACKSTEAD_TOKEN a value")

    def test_a_site_part_that_gets_the_deploy_token_fails(self) -> None:
        self.change("    TEME_STACKSTEAD_TOKEN: ''\n", "")
        self.assertProblem("must set TEME_STACKSTEAD_TOKEN to")

    def test_an_updater_with_a_health_check_fails(self) -> None:
        self.change("        healthcheck:\n            disable: true\n", "        healthcheck:\n            test: ['CMD', 'true']\n")
        self.assertProblem("updater's health check must be off")

    def test_a_token_anywhere_in_the_repository_fails(self) -> None:
        self.change("# Changelog\n", "# Changelog\n\nss_d_" + "x" * 40 + "\n", self.root / "CHANGELOG.md")
        self.assertProblem("shaped like a Stackstead token")

    def test_a_changelog_behind_meta_fails(self) -> None:
        meta = json.loads((self.root / "meta.json").read_text(encoding="utf-8"))
        meta["version"] = "9.9.9"
        (self.root / "meta.json").write_text(json.dumps(meta, indent=4), encoding="utf-8")
        self.assertProblem("CHANGELOG.md's newest heading")


class BumpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = copy_of_repository()
        self.was = META["teme"]["version"]
        major, minor, patch = (int(part) for part in META["version"].split("."))
        self.next = f"{major}.{minor}.{patch + 1}"

    def tearDown(self) -> None:
        shutil.rmtree(self.root)

    def test_moves_every_part_meta_the_readme_and_the_changelog(self) -> None:
        said = bump.bump("99.0.0", DIGEST, self.root, today="2026-12-01")

        meta = json.loads((self.root / "meta.json").read_text(encoding="utf-8"))
        compose = (self.root / "compose.yml").read_text(encoding="utf-8")
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        changelog = (self.root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual("The installer installs 99.0.0 now.", said)
        self.assertEqual({"version": "99.0.0", "image": "ghcr.io/temecms/teme", "digest": DIGEST}, meta["teme"])
        self.assertEqual(self.next, meta["version"])
        self.assertEqual(6, compose.count(f"image: ghcr.io/temecms/teme:99.0.0@{DIGEST}"))
        self.assertNotIn(f"teme:{self.was}", compose)
        self.assertIn("Teme 99.0.0", readme)
        self.assertIn(f"## {self.next} — 2026-12-01\n\n- Installs Teme 99.0.0.\n", changelog)

    def test_leaves_an_installer_that_passes_its_checks(self) -> None:
        bump.bump("99.0.0", DIGEST, self.root)
        self.assertEqual([], problems_in(self.root))

    def test_never_moves_back(self) -> None:
        before = (self.root / "meta.json").read_text(encoding="utf-8")
        self.assertIn("nothing was changed", bump.bump("0.0.1", DIGEST, self.root))
        self.assertEqual(before, (self.root / "meta.json").read_text(encoding="utf-8"))

    def test_refuses_what_isnt_a_release_or_a_digest(self) -> None:
        for version, digest in (("latest", DIGEST), ("v99.0.0", DIGEST), ("99.0.0", "sha256:short")):
            with self.subTest(version=version, digest=digest), self.assertRaises(ValueError):
                bump.bump(version, digest, self.root)

    def test_orders_prereleases_before_the_release(self) -> None:
        self.assertLess(bump.key("1.0.0-alpha.1"), bump.key("1.0.0-rc.1"))
        self.assertLess(bump.key("1.0.0-rc.1"), bump.key("1.0.0"))


if __name__ == "__main__":
    unittest.main()
