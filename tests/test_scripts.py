"""Tests for scripts/check.py, scripts/bump.py and scripts/make_secrets.py.

  python3 -m unittest discover -s tests
"""

import base64
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bump  # noqa: E402
import check  # noqa: E402
import make_secrets as site_secrets  # noqa: E402

DIGEST = "sha256:" + "a" * 64


def copy_of_repository() -> Path:
    """The files the scripts read, in a folder of their own."""
    root = Path(tempfile.mkdtemp())
    (root / "compose").mkdir()
    for name in ("meta.json", "README.md", "CHANGELOG.md"):
        shutil.copy(ROOT / name, root / name)
    shutil.copy(ROOT / "compose" / "teme.yml", root / "compose" / "teme.yml")
    return root


class Checked:
    """Runs check.py against a copy of the repository, and gives back its problems."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def problems(self) -> list:
        saved = (check.ROOT, check.META, check.README, check.CHANGELOG)
        check.ROOT, check.META = self.root, self.root / "meta.json"
        check.README, check.CHANGELOG = self.root / "README.md", self.root / "CHANGELOG.md"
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
        self.compose = self.root / "compose" / "teme.yml"

    def tearDown(self) -> None:
        shutil.rmtree(self.root)

    def change(self, old: str, new: str, path: Path | None = None) -> None:
        path = path or self.compose
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def assertProblem(self, words: str) -> None:
        found = Checked(self.root).problems()
        self.assertTrue(any(words in sentence for sentence in found), f"no problem with {words!r} in {found}")

    def test_the_installer_as_it_is_passes(self) -> None:
        self.assertEqual([], Checked(self.root).problems())

    def test_a_key_stackstead_refuses_fails(self) -> None:
        self.change("        stop_grace_period: 30s\n", "        stop_grace_period: 30s\n        env_file: .env\n")
        self.assertProblem("env_file makes Stackstead refuse the file")

    def test_a_key_stackstead_drops_fails(self) -> None:
        self.change("        stop_grace_period: 30s\n", "        stop_grace_period: 30s\n        user: '9990:9990'\n")
        self.assertProblem("user is not carried over")

    def test_a_default_in_a_reference_fails(self) -> None:
        self.change("PAGE_CACHE_DRIVER: static", "PAGE_CACHE_DRIVER: ${PAGE_CACHE_DRIVER:-static}")
        self.assertProblem("fills only plain ${NAME}")

    def test_a_digest_in_the_file_fails(self) -> None:
        self.change("image: ghcr.io/temecms/teme:1.7.0\n", f"image: ghcr.io/temecms/teme:1.7.0@{DIGEST}\n")
        self.assertProblem("no digest")

    def test_a_part_on_another_release_fails(self) -> None:
        text = self.compose.read_text(encoding="utf-8")
        version = json.loads((self.root / "meta.json").read_text(encoding="utf-8"))["teme"]["version"]
        last = text.rfind(f"ghcr.io/temecms/teme:{version}")
        self.compose.write_text(text[:last] + "ghcr.io/temecms/teme:0.0.1" + text[last + len(f"ghcr.io/temecms/teme:{version}"):], encoding="utf-8")
        self.assertProblem("the release meta.json names")

    def test_a_link_to_the_database_fails(self) -> None:
        self.change("        stop_grace_period: 30s\n", "        stop_grace_period: 30s\n        depends_on: [teme-db]\n")
        self.assertProblem("must not depend on anything")

    def test_database_url_in_a_part_fails(self) -> None:
        self.change("    PAGE_CACHE_DRIVER: static\n", "    PAGE_CACHE_DRIVER: static\n    DATABASE_URL: postgresql://teme@teme-db/app\n")
        self.assertProblem("must not set DATABASE_URL")

    def test_a_database_that_isnt_postgresql_18_fails(self) -> None:
        self.change("image: postgres:18\n", "image: postgres:17\n")
        self.assertProblem("teme-db must be image postgres:18")

    def test_a_changelog_behind_meta_fails(self) -> None:
        meta = json.loads((self.root / "meta.json").read_text(encoding="utf-8"))
        meta["version"] = "9.9.9"
        (self.root / "meta.json").write_text(json.dumps(meta, indent=4), encoding="utf-8")
        self.assertProblem("CHANGELOG.md's newest heading")

    def test_a_readme_without_the_role_fails(self) -> None:
        self.change("CREATE DATABASE app_verify OWNER teme", "CREATE DATABASE app_verify", self.root / "README.md")
        self.assertProblem("CREATE DATABASE app_verify OWNER teme")


class BumpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = copy_of_repository()
        meta = json.loads((ROOT / "meta.json").read_text(encoding="utf-8"))
        self.was = meta["teme"]["version"]
        major, minor, patch = (int(part) for part in meta["version"].split("."))
        self.next = f"{major}.{minor}.{patch + 1}"

    def tearDown(self) -> None:
        shutil.rmtree(self.root)

    def test_moves_every_part_meta_the_readme_and_the_changelog(self) -> None:
        said = bump.bump("99.0.0", DIGEST, self.root, today="2026-12-01")

        meta = json.loads((self.root / "meta.json").read_text(encoding="utf-8"))
        compose = (self.root / "compose" / "teme.yml").read_text(encoding="utf-8")
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        changelog = (self.root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual("The installer installs 99.0.0 now.", said)
        self.assertEqual({"version": "99.0.0", "image": "ghcr.io/temecms/teme", "digest": DIGEST}, meta["teme"])
        self.assertEqual(self.next, meta["version"])
        self.assertEqual(4, compose.count("image: ghcr.io/temecms/teme:99.0.0"))
        self.assertNotIn(f"teme:{self.was}", compose)
        self.assertIn("Teme 99.0.0", readme)
        self.assertNotIn(f"Teme {self.was}.", readme)
        self.assertIn(f"## {self.next} — 2026-12-01\n\n- Installs Teme 99.0.0.\n", changelog)

    def test_leaves_an_installer_that_passes_its_checks(self) -> None:
        bump.bump("99.0.0", DIGEST, self.root)
        self.assertEqual([], Checked(self.root).problems())

    def test_never_moves_back(self) -> None:
        before = (self.root / "meta.json").read_text(encoding="utf-8")
        self.assertIn("nothing was changed", bump.bump("0.0.1", DIGEST, self.root))
        self.assertEqual(before, (self.root / "meta.json").read_text(encoding="utf-8"))

    def test_refuses_what_isnt_a_release_or_a_digest(self) -> None:
        with self.assertRaises(ValueError):
            bump.bump("latest", DIGEST, self.root)
        with self.assertRaises(ValueError):
            bump.bump("v99.0.0", DIGEST, self.root)
        with self.assertRaises(ValueError):
            bump.bump("99.0.0", "sha256:short", self.root)

    def test_orders_prereleases_before_the_release(self) -> None:
        self.assertLess(bump.key("1.0.0-alpha.1"), bump.key("1.0.0-rc.1"))
        self.assertLess(bump.key("1.0.0-rc.1"), bump.key("1.0.0"))


class SecretsTest(unittest.TestCase):
    def test_the_app_key_is_base64_of_32_bytes(self) -> None:
        key = site_secrets.app_key()
        self.assertTrue(key.startswith("base64:"))
        self.assertEqual(32, len(base64.b64decode(key.removeprefix("base64:"), validate=True)))

    def test_the_password_is_64_hex_digits_and_new_each_time(self) -> None:
        self.assertRegex(site_secrets.db_password(), re.compile(r"^[0-9a-f]{64}$"))
        self.assertNotEqual(site_secrets.db_password(), site_secrets.db_password())


if __name__ == "__main__":
    unittest.main()
