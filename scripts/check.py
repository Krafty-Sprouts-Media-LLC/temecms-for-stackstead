#!/usr/bin/env python3
"""Checks the installer before it is published: meta.json, the Compose file, the README and the changelog agree, and
the Compose file is one Stackstead's Import Compose file takes as it is. Needs Python 3.11 or later and Docker
Compose; --registry also asks the registry for the release's digest (needs docker buildx).

  python3 scripts/check.py [--registry]
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
META = ROOT / "meta.json"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"

# The parts that run the site, in the order the file gives them (web first: the release step runs in a copy of the
# deploy group's first part), and what each one runs.
SITE = {
    "web": None,
    "worker": ["/usr/local/lib/teme/queue-workers", "php", "artisan", "queue:work", "--tries=3", "--max-time=3600", "--memory=192"],
    "worker-long": ["php", "artisan", "queue:work", "database-long", "--queue=long", "--tries=3", "--max-time=3600", "--memory=384"],
    "scheduler": ["php", "artisan", "schedule:work"],
}
PARTS = [*SITE, "installer", "updater"]
GRACE = {"web": "30s", "worker": "6m", "worker-long": "6m", "scheduler": "30m", "installer": "2m", "updater": "1m"}
HEALTH = {
    "web": ["CMD", "teme-healthcheck"],
    "worker": ["CMD", "healthcheck-queue"],
    "worker-long": ["CMD", "healthcheck-queue"],
    "scheduler": ["CMD", "healthcheck-schedule"],
    "installer": ["CMD", "test", "-f", "/tmp/teme-installer-ready"],
    # Off, as in Teme's own files: a crashed updater must never make the host replace a site that works.
    "updater": None,
}
# Measured (Stackstead's docs/measurements, #1619). A queue worker's --memory stays below its limit, so it restarts
# itself between jobs before the kernel stops it.
LIMITS = {
    "web": ("1", "768m"), "worker": ("0.5", "256m"), "worker-long": ("0.5", "512m"),
    "scheduler": ("0.25", "512m"), "installer": ("0.5", "512m"), "updater": ("0.25", "128m"),
}
ONE_COPY = {"scheduler", "installer", "updater"}
GROUP = {"deploy-group": "teme", "release-step": "php artisan teme:deploy"}

# Teme's address is Stackstead's PUBLIC_URL: web's main address, which the whole deploy group gets.
URL = "${PUBLIC_URL}"
CORE = {
    "APP_URL": URL, "APP_KEY": "${APP_KEY}", "PGCONNECT_TIMEOUT": "3", "PAGE_CACHE_DRIVER": "static",
    "TEME_EXTENSIONS_PATH": "/var/teme/extensions",
    # The deploy token is the updater's alone, so every other part sets it empty.
    "TEME_STACKSTEAD_TOKEN": "",
}
# The settings Teme's media disks read: every part that runs the site passes each, empty when unset.
MEDIA = [
    "MEDIA_STORAGE", "MEDIA_DISK", "MEDIA_ORIGINALS_DISK", "MEDIA_URL",
    "MEDIA_BUCKET", "MEDIA_ORIGINALS_BUCKET", "MEDIA_BUCKET_ROOT", "MEDIA_ORIGINALS_BUCKET_ROOT",
    "MEDIA_BUCKET_ENDPOINT", "MEDIA_BUCKET_REGION", "MEDIA_BUCKET_PATH_STYLE",
    "MEDIA_BUCKET_ACCESS_KEY_ID", "MEDIA_BUCKET_SECRET_ACCESS_KEY", "MEDIA_BUCKET_URL", "MEDIA_BUCKET_ACL",
]
# The installer's whole environment: the core, its role, and empty values that keep the site's secrets out of it
# when they are Shared variables.
INSTALLER = {**CORE, "TEME_EXTENSIONS_ROLE": "installer", "MEDIA_BUCKET_ACCESS_KEY_ID": "", "MEDIA_BUCKET_SECRET_ACCESS_KEY": "", "MAIL_PASSWORD": "", "TEME_GITHUB_TOKEN": ""}
SITE_VOLUMES = [("media", "/var/www/html/storage/app", False), ("page-cache", "/var/www/html/storage/page-cache", False), ("extensions", "/var/teme/extensions", True)]
# The updater's whole environment: Teme's address, key and connection timeout, the platform and the panel's address,
# and empty values that keep the site's secrets out of it. The deploy token is never in the file: it is pasted in
# Settings › Updates, or set on this part alone. Written as a required ${...}, Stackstead's import would make a random
# value for it, because its name holds TOKEN, and that value would win over the pasted one.
UPDATER = {
    "APP_URL": URL, "APP_KEY": "${APP_KEY}", "PGCONNECT_TIMEOUT": "3",
    "TEME_UPDATER_PLATFORM": "stackstead",
    "TEME_STACKSTEAD_URL": "${TEME_STACKSTEAD_URL:?set TEME_STACKSTEAD_URL to the Stackstead panel's https:// address}",
    "MEDIA_BUCKET_ACCESS_KEY_ID": "", "MEDIA_BUCKET_SECRET_ACCESS_KEY": "", "MAIL_PASSWORD": "", "TEME_GITHUB_TOKEN": "",
}
# A deploy token's shape: never anywhere in the repository.
TOKEN_SHAPE = re.compile(r"\bss_[dp]_[A-Za-z0-9]{8,}")
# The variables a person or Stackstead must give: TEME_STACKSTEAD_URL by hand, APP_KEY made on import, PUBLIC_URL
# set by Stackstead at each deploy.
REQUIRED = {"PUBLIC_URL", "TEME_STACKSTEAD_URL", "APP_KEY"}

# Stackstead's importer (internal/compose/plan.go) refuses a file with any other key.
TOP_KEYS = {"version", "name", "services", "networks", "volumes", "secrets", "configs"}
SERVICE_KEYS = set("""annotations attach blkio_config build cap_add cap_drop cgroup cgroup_parent command configs
    container_name cpu_count cpu_percent cpu_period cpu_quota cpu_rt_period cpu_rt_runtime cpu_shares cpus cpuset
    depends_on deploy develop device_cgroup_rules devices dns dns_opt dns_search domainname entrypoint environment
    expose extends external_links extra_hosts gpus group_add healthcheck hostname image init ipc isolation labels links
    logging mac_address mem_limit mem_reservation mem_swappiness memswap_limit network_mode networks oom_kill_disable
    oom_score_adj pid pids_limit platform ports post_start pre_stop privileged profiles pull_policy read_only restart
    runtime scale security_opt shm_size stdin_open stop_grace_period stop_signal storage_opt sysctls tmpfs tty ulimits
    user userns_mode uts volumes volumes_from working_dir""".split())
# Of those, the ones this file may use: Stackstead carries each over as written.
CARRIED = {"image", "command", "entrypoint", "user", "environment", "volumes", "expose", "healthcheck", "stop_grace_period", "deploy", "depends_on", "x-stackstead"}
MAKERS_TALK = re.compile(r"\bI-\d+|\bwe\b|decided|the owner|for now|not finished|\b20\d\d-\d\d-\d\d\b", re.I)
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")

problems = []


def problem(sentence: str) -> None:
    problems.append(sentence)


def to_bytes(size: str) -> int:
    """A Compose size such as 768m or 1g, in bytes."""
    found = re.fullmatch(r"(\d+)([kmg]?)", size.lower())
    if found is None:
        return -1
    number, unit = found.groups()
    return int(number) * 1024 ** {"": 0, "k": 1, "m": 2, "g": 3}[unit]


def compose_path() -> Path:
    return ROOT / json.loads(META.read_text(encoding="utf-8"))["compose"]


def compose() -> dict:
    """The Compose file as Docker Compose reads it, anchors resolved, nothing filled in."""
    command = ["docker", "compose", "-p", "teme", "-f", str(compose_path()), "config", "--no-interpolate", "--format", "json"]
    found = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    if found.returncode != 0:
        raise SystemExit(f"docker compose config failed: {found.stderr.strip()}")
    return json.loads(found.stdout)


def raw_keys(text: str) -> tuple:
    """The file's top-level keys, and each service's keys in the order written, read from the text: Docker Compose's
    output adds keys of its own and loses the order."""
    top = re.findall(r"^([A-Za-z_][\w-]*):", text, re.M)
    services = {}
    block = re.search(r"^services:\n(.*?)(?=^\S|\Z)", text, re.M | re.S)
    current = None
    for line in (block.group(1) if block else "").splitlines():
        if found := re.match(r"^ {4}([A-Za-z0-9_-]+):\s*$", line):
            current = found.group(1)
            services[current] = []
        elif current and (found := re.match(r"^ {8}([A-Za-z_][\w-]*):", line)):
            services[current].append(found.group(1))
    return top, services


def check_meta() -> dict:
    meta = json.loads(META.read_text(encoding="utf-8"))
    if list(meta.keys()) != ["id", "name", "version", "teme", "compose"]:
        problem("meta.json must have id, name, version, teme and compose, in that order.")
    if not SEMVER.fullmatch(str(meta.get("version"))):
        problem("meta.json's version isn't the installer's own version, such as 1.1.0.")
    teme = meta.get("teme", {})
    if not SEMVER.fullmatch(str(teme.get("version"))):
        problem("meta.json's teme.version isn't a Teme release, such as 1.8.1.")
    if teme.get("image") != "ghcr.io/temecms/teme":
        problem("meta.json's teme.image must be ghcr.io/temecms/teme.")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", str(teme.get("digest"))):
        problem("meta.json's teme.digest must be sha256: and 64 hex digits.")
    newest = re.search(r"^## (\S+)", CHANGELOG.read_text(encoding="utf-8"), re.M)
    if newest is None or newest.group(1) != meta.get("version"):
        problem("CHANGELOG.md's newest heading must be meta.json's version.")
    return meta


def check_compose(meta: dict) -> None:
    text = compose_path().read_text(encoding="utf-8")
    top, keys = raw_keys(text)
    for key in top:
        if not (key in TOP_KEYS or key.startswith("x-")):
            problem(f"The top-level key {key} makes Stackstead refuse the file.")
    for name, found in keys.items():
        for key in found:
            if key not in SERVICE_KEYS and not key.startswith("x-"):
                problem(f"{name}: {key} makes Stackstead refuse the file.")
            elif key not in CARRIED:
                problem(f"{name}: {key} is not one this file uses; Stackstead may not carry it over as written.")
    if list(keys)[:1] != ["web"]:
        problem("web must be the file's first service: the release step runs in a copy of the group's first part.")

    values = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    for name, form in re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)([^}]*)\}", values):
        if name in REQUIRED:
            continue
        if name not in MEDIA or form != ":-" + ("server" if name == "MEDIA_STORAGE" else ""):
            problem(f"${{{name}{form}}}: only {', '.join(sorted(REQUIRED))} are required; a media setting has its default.")
    if re.search(r"(?<!\$)\$[A-Za-z_]", values):
        problem("Stackstead fills ${NAME} only: a bare $NAME is left as written.")
    if ":latest" in text:
        problem("The file names a latest tag.")

    services = compose()["services"]
    if sorted(services) != sorted([*PARTS, "teme-db"]):
        problem(f"The file must have exactly {', '.join(PARTS)} and teme-db.")
        return
    image = f"{meta['teme']['image']}:{meta['teme']['version']}@{meta['teme']['digest']}"
    for name in PARTS:
        service = services[name]
        if service.get("image") != image:
            problem(f"{name} must run {image}, the release and digest meta.json names.")
        if sorted(service.get("depends_on", {})) != ["teme-db"]:
            problem(f"{name} must depend on teme-db alone, so it is linked to it and gets DATABASE_URL.")
        environment = service.get("environment", {})
        for forbidden in ("DATABASE_URL", "DB_URL", "DB_HOST", "DB_DATABASE", "DB_USERNAME", "DB_PASSWORD"):
            if forbidden in environment:
                problem(f"{name} must not set {forbidden}: the login comes from teme-db's DATABASE_URL.")
        if name != "updater" and ("TEME_UPDATER_PLATFORM" in environment or "TEME_STACKSTEAD_URL" in environment):
            problem(f"{name} must not set the updater's settings.")
        if environment.get("TEME_STACKSTEAD_TOKEN", ""):
            problem(f"{name} must not give TEME_STACKSTEAD_TOKEN a value: the deploy token is never written in the file.")
        health = service.get("healthcheck", {})
        if HEALTH[name] is None:
            if health.get("disable") is not True:
                problem(f"{name}'s health check must be off.")
        elif health.get("test") != HEALTH[name]:
            problem(f"{name}'s health check must be {' '.join(HEALTH[name])}.")
        if service.get("stop_grace_period") != GRACE[name]:
            problem(f"{name}'s stop_grace_period must be {GRACE[name]}.")
        limits = service.get("deploy", {}).get("resources", {}).get("limits", {})
        cpus, memory = LIMITS[name]
        if str(limits.get("cpus")) != cpus or to_bytes(str(limits.get("memory"))) != to_bytes(memory):
            problem(f"{name}'s limits must be {cpus} CPUs and {memory}.")
        block = service.get("x-stackstead", {})
        wanted = {**GROUP, **({"one-copy-at-a-time": True} if name in ONE_COPY else {})}
        if block != wanted:
            problem(f"{name}'s x-stackstead must be {wanted}.")

    for name, command in SITE.items():
        service = services[name]
        if service.get("command") != command or service.get("entrypoint") or service.get("user"):
            problem(f"{name} must run {command} through the image's own entrypoint and user.")
        environment = service.get("environment", {})
        for key, value in CORE.items():
            if environment.get(key) != value:
                problem(f"{name} must set {key} to {value}.")
        for media in MEDIA:
            default = "server" if media == "MEDIA_STORAGE" else ""
            if environment.get(media) != f"${{{media}:-{default}}}":
                problem(f"{name} must pass {media}, defaulting to {default or 'empty'}.")
        mounted = [(v["source"], v["target"], bool(v.get("read_only"))) for v in service.get("volumes", [])]
        if mounted != SITE_VOLUMES:
            problem(f"{name} must mount media and page-cache, and extensions read-only.")
    # The image sets 20 itself, which would win over Teme's sizing: empty, Teme works it out from web's memory limit.
    if services["web"]["environment"].get("PHP_FPM_PM_MAX_CHILDREN") != "":
        problem("web must set PHP_FPM_PM_MAX_CHILDREN empty, so Teme works it out from web's memory limit instead of the image's 20.")
    if [str(port) for port in services["web"].get("expose", [])] != ["8080"]:
        problem("web must expose 8080 alone: Stackstead's proxy serves it at the site's address.")
    for name in PARTS:
        if services[name].get("ports"):
            problem(f"{name} must publish no port: Stackstead's proxy publishes the site itself.")
        if name != "web" and services[name].get("expose"):
            problem(f"{name} must expose no port.")
    if re.search(r"localhost|127\.0\.0\.1", values):
        problem("No localhost address in a value: Stackstead copies it, and it overrides a linked database's address.")

    installer = services["installer"]
    if installer.get("user") != "9990:9990":
        problem("The installer must run as its own user, 9990:9990.")
    if installer.get("entrypoint") != ["php", "artisan", "teme:installer"] or installer.get("command"):
        problem("The installer's entrypoint must be php artisan teme:installer, with no command.")
    if installer.get("environment", {}) != INSTALLER:
        problem(f"The installer's environment must be exactly {', '.join(INSTALLER)}, its secrets empty.")
    mounted = [(v["source"], v["target"], bool(v.get("read_only"))) for v in installer.get("volumes", [])]
    if mounted != [("extensions", "/var/teme/extensions", False)]:
        problem("The installer must mount extensions alone, and write it.")

    updater = services["updater"]
    if updater.get("command") != ["php", "artisan", "teme:updater"] or updater.get("entrypoint") or updater.get("user"):
        problem("The updater must run php artisan teme:updater through the image's own entrypoint and user.")
    if updater.get("environment", {}) != UPDATER:
        problem(f"The updater's environment must be exactly {', '.join(UPDATER)}, its secrets empty and no token.")
    if updater.get("volumes"):
        problem("The updater mounts no volume: it only calls Stackstead's deploy API.")

    db = services["teme-db"]
    if db.get("image") != "postgres:18" or set(db) - {"image", "networks", "command", "entrypoint"}:
        problem("teme-db must be image postgres:18 alone, so Stackstead offers it as a managed PostgreSQL 18.")


def check_no_tokens() -> None:
    """No file the repository tracks holds anything shaped like a Stackstead token."""
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    names = tracked.stdout.splitlines() if tracked.returncode == 0 else [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    for name in names:
        path = ROOT / name
        if path.is_file() and TOKEN_SHAPE.search(path.read_text(encoding="utf-8", errors="ignore")):
            problem(f"{name} holds something shaped like a Stackstead token (ss_d_… or ss_p_…): never write a token into the repository.")


def check_words(meta: dict) -> None:
    comments = "\n".join(line for line in compose_path().read_text(encoding="utf-8").splitlines() if line.lstrip().startswith("#"))
    if MAKERS_TALK.search(comments):
        problem("The Compose file's comments read as notes between its makers.")
    readme = README.read_text(encoding="utf-8")
    if MAKERS_TALK.search(readme):
        problem("README.md reads as notes between its makers.")
    if "`PUBLIC_URL`" not in readme:
        problem("README.md must say that Teme's address is Stackstead's PUBLIC_URL.")
    if "`TEME_URL`" in readme:
        problem("README.md must not ask for TEME_URL: Teme's address is Stackstead's PUBLIC_URL.")
    if f"Teme {meta['teme']['version']}" not in readme:
        problem("README.md must name the Teme release the installer installs.")
    if "php artisan teme:deploy" not in readme:
        problem("README.md must name the release step, php artisan teme:deploy.")


def check_registry(meta: dict) -> None:
    reference = f"{meta['teme']['image']}:{meta['teme']['version']}"
    found = subprocess.run(["docker", "buildx", "imagetools", "inspect", reference, "--format", "{{json .Manifest.Digest}}"],
                           capture_output=True, text=True, encoding="utf-8")
    if found.returncode != 0:
        problem(f"The registry has no {reference}: {found.stderr.strip()}")
    elif json.loads(found.stdout) != meta["teme"]["digest"]:
        problem(f"{reference} is {json.loads(found.stdout)} in the registry, not meta.json's digest.")


def main(argv: list) -> int:
    meta = check_meta()
    check_compose(meta)
    check_words(meta)
    check_no_tokens()
    if "--registry" in argv:
        check_registry(meta)
    for sentence in problems:
        print(f"FAIL: {sentence}", file=sys.stderr)
    if problems:
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
