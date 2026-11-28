#!/usr/bin/env python3
"""Moves the installer to a Teme release: the image tag and digest of every Teme part in the Compose file, the release and its
digest in meta.json, the release named in the README, and a new patch version of the installer with "Installs Teme X."
under its own heading in CHANGELOG.md.

An installer that installs a newer release already is left as it is, so a patch to an older line never moves it back.

  python3 scripts/bump.py 1.7.1 sha256:<64 hex digits>
"""

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Teme's own pattern for a release's version: never "latest", never a "v".
VERSION = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-(alpha|beta|rc)\.(0|[1-9]\d*))?\Z")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}\Z")
STAGES = {"alpha": 0, "beta": 1, "rc": 2}


def key(version: str) -> tuple:
    """Orders versions as Teme does: 1.0.0-alpha.1 < 1.0.0-beta.1 < 1.0.0-rc.1 < 1.0.0."""
    found = VERSION.match(version)
    if found is None:
        raise ValueError(f"{version} isn't a release's version.")
    major, minor, patch = (int(found.group(i)) for i in (1, 2, 3))
    if found.group(5) is None:
        return (major, minor, patch, 3, 0)
    return (major, minor, patch, STAGES[found.group(5)], int(found.group(6)))


def bump(version: str, digest: str, root: Path = ROOT, today: str | None = None) -> str:
    """Rewrites the files for the release, and says what happened."""
    key(version)
    if not DIGEST.match(digest):
        raise ValueError(f"{digest} isn't sha256: and 64 hex digits.")
    today = today or date.today().isoformat()
    meta_file = root / "meta.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    compose_file = root / meta["compose"]
    compose = compose_file.read_text(encoding="utf-8")

    was = meta["teme"]["version"]
    if key(was) >= key(version):
        return f"The installer installs {was} already; nothing was changed."
    image = re.escape(meta["teme"]["image"])
    pinned = rf"^(\s*image: {image}:){re.escape(was)}@sha256:[0-9a-f]{{64}}$"
    if len(re.findall(pinned, compose, re.M)) != 5:
        raise RuntimeError("The Compose file doesn't run the release meta.json names in each of its five Teme parts; nothing was changed.")

    major, minor, patch = (int(part) for part in str(meta["version"]).split("."))
    installer = f"{major}.{minor}.{patch + 1}"
    meta["version"] = installer
    meta["teme"]["version"] = version
    meta["teme"]["digest"] = digest
    meta_file.write_text(json.dumps(meta, indent=4) + "\n", encoding="utf-8", newline="\n")
    compose_file.write_text(re.sub(pinned, rf"\g<1>{version}@{digest}", compose, flags=re.M), encoding="utf-8", newline="\n")

    readme_file = root / "README.md"
    if readme_file.exists():
        readme = readme_file.read_text(encoding="utf-8")
        readme = readme.replace(f"Teme {was}", f"Teme {version}").replace(f"ghcr.io/temecms/teme:{was}", f"ghcr.io/temecms/teme:{version}")
        readme = re.sub(r"^(\s*Tag: `)[^`]+(`)", rf"\g<1>{version}\g<2>", readme, flags=re.M)
        readme_file.write_text(readme, encoding="utf-8", newline="\n")

    changelog_file = root / "CHANGELOG.md"
    if changelog_file.exists():
        changelog = changelog_file.read_text(encoding="utf-8")
        entry = f"## {installer} — {today}\n\n- Installs Teme {version}.\n\n"
        first = changelog.find("\n## ")
        changelog = changelog[: first + 1] + entry + changelog[first + 1:] if first != -1 else changelog.rstrip("\n") + "\n\n" + entry
        changelog_file.write_text(changelog, encoding="utf-8", newline="\n")

    return f"The installer installs {version} now."


def main(argv: list) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(bump(argv[0], argv[1]))
    except ValueError as refused:
        print(refused, file=sys.stderr)
        return 2
    except RuntimeError as refused:
        print(refused, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
