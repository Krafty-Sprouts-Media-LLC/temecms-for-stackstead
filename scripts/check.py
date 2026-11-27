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

# The parts that run Teme, and what each one runs.
PARTS = {
    "web": None,
    "worker": ["/usr/local/lib/teme/queue-workers", "php", "artisan", "queue:work", "--tries=3", "--max-time=3600", "--memory=512"],
    "worker-long": ["php", "artisan", "queue:work", "database-long", "--queue=long", "--tries=3", "--max-time=3600", "--memory=512"],
    "scheduler": ["php", "artisan", "schedule:work"],
}
GRACE = {"web": "30s", "worker": "6m", "worker-long": "6m", "scheduler": "30m"}
HEALTH = {"web": "teme-healthcheck", "worker": "healthcheck-queue", "worker-long": "healthcheck-queue", "scheduler": "healthcheck-schedule"}
LIMITS = {"web": ("1", "1g"), "worker": ("0.5", "768m"), "worker-long": ("0.5", "1536m"), "scheduler": ("0.25", "512m")}

# What every part of the site needs; the three ${...} are the Shared variables a person sets.
ENVIRONMENT = {
    "APP_URL": "${TEME_URL}",
    "APP_KEY": "${TEME_APP_KEY}",
    "DB_HOST": "teme-db",
    "DB_PORT": "5432",
    "DB_DATABASE": "app",
    "DB_USERNAME": "teme",
    "DB_PASSWORD": "${TEME_DB_PASSWORD}",
    "TEME_VERIFY_DATABASE": "app_verify",
    "PGCONNECT_TIMEOUT": "3",
    "PAGE_CACHE_DRIVER": "static",
}
REQUIRED = {"TEME_URL", "TEME_APP_KEY", "TEME_DB_PASSWORD"}
VOLUMES = ["media:/var/www/html/storage/app", "page-cache:/var/www/html/storage/page-cache"]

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
# Of those, the ones this file may use: the rest are accepted but not carried over, or reported as not supported, so a
# file that used them would run differently from how it reads.
CARRIED = {"image", "command", "environment", "volumes", "ports", "healthcheck", "stop_grace_period", "deploy"}
MAKERS_TALK = re.compile(r"\bI-\d+|\bwe\b|decided|the owner|for now|not finished|\b20\d\d-\d\d-\d\d\b", re.I)
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")

problems = []


def problem(sentence: str) -> None:
    problems.append(sentence)


def to_bytes(size: str) -> int:
    """A Compose size such as 768m or 1g, in bytes, as docker compose config writes it."""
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
    """The file's top-level keys and each service's keys, read as plain YAML would: Docker Compose's output adds
    keys of its own, so they are read from the text."""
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
        problem("meta.json's version isn't the installer's own version, such as 1.0.0.")
    teme = meta.get("teme", {})
    if not SEMVER.fullmatch(str(teme.get("version"))):
        problem("meta.json's teme.version isn't a Teme release, such as 1.7.0.")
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
                problem(f"{name}: {key} is not carried over by Stackstead's import; leave it out.")

    # The values, without comment lines: Stackstead reads ${...} in values only.
    values = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    if re.search(r"\$\{[A-Za-z_][A-Za-z0-9_]*[:?-]", values):
        problem("Stackstead fills only plain ${NAME}: a ${NAME:-default} or ${NAME:?message} would be left as written.")
    named = set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", values))
    if named != REQUIRED:
        problem(f"The file must name exactly the Shared variables {', '.join(sorted(REQUIRED))}; it names {', '.join(sorted(named))}.")
    if "@sha256" in text or ":latest" in text:
        problem("Stackstead's import reads an image as name:tag: no digest and no latest in the file.")

    services = compose()["services"]
    if sorted(services) != sorted([*PARTS, "teme-db"]):
        problem(f"The file must have exactly {', '.join(PARTS)} and teme-db.")
        return
    image = f"{meta['teme']['image']}:{meta['teme']['version']}"
    for name, command in PARTS.items():
        service = services[name]
        if service.get("image") != image:
            problem(f"{name} must run {image}, the release meta.json names.")
        if service.get("command") != command:
            problem(f"{name}'s command must be {command}.")
        environment = service.get("environment", {})
        for key, value in ENVIRONMENT.items():
            if environment.get(key) != value:
                problem(f"{name} must set {key} to {value}.")
        for forbidden in ("DATABASE_URL", "DB_URL", "TEME_EXTENSIONS_PATH", "TEME_UPDATER_PLATFORM"):
            if forbidden in environment:
                problem(f"{name} must not set {forbidden}.")
        mounted = [f"{v['source']}:{v['target']}" for v in service.get("volumes", [])]
        if mounted != VOLUMES:
            problem(f"{name} must mount {', '.join(VOLUMES)}.")
        if service.get("depends_on"):
            problem(f"{name} must not depend on anything: depends_on links it to the database, whose DATABASE_URL would replace Teme's own login.")
        test = service.get("healthcheck", {}).get("test", [])
        if test != ["CMD", HEALTH[name]]:
            problem(f"{name}'s health check must be CMD {HEALTH[name]}.")
        if service.get("stop_grace_period") != GRACE[name]:
            problem(f"{name}'s stop_grace_period must be {GRACE[name]}.")
        limits = service.get("deploy", {}).get("resources", {}).get("limits", {})
        cpus, memory = LIMITS[name]
        if str(limits.get("cpus")) != cpus or to_bytes(str(limits.get("memory"))) != to_bytes(memory):
            problem(f"{name}'s limits must be {cpus} CPUs and {memory}.")
    ports = services["web"].get("ports", [])
    if len(ports) != 1 or ports[0].get("target") != 8080 or ports[0].get("published"):
        problem("web's one port must be 8080, unpublished: Stackstead serves it at its address.")
    for name in ("worker", "worker-long", "scheduler"):
        if services[name].get("ports"):
            problem(f"{name} must have no port.")
    if services["web"]["environment"].get("PHP_FPM_PM_MAX_CHILDREN") != "10":
        problem("web must set PHP_FPM_PM_MAX_CHILDREN to 10.")
    db = services["teme-db"]
    if db.get("image") != "postgres:18" or set(db) - {"image", "networks", "command", "entrypoint"}:
        problem("teme-db must be image postgres:18 alone, so Stackstead offers it as a managed PostgreSQL 18.")


def check_words(meta: dict) -> None:
    comments = "\n".join(line for line in compose_path().read_text(encoding="utf-8").splitlines() if line.lstrip().startswith("#"))
    if MAKERS_TALK.search(comments):
        problem("The Compose file's comments read as notes between its makers.")
    readme = README.read_text(encoding="utf-8")
    if MAKERS_TALK.search(readme):
        problem("README.md reads as notes between its makers.")
    for name in sorted(REQUIRED):
        if f"`{name}`" not in readme:
            problem(f"README.md must say how to set {name}.")
    if f"Teme {meta['teme']['version']}" not in readme:
        problem("README.md must name the Teme release the installer installs.")
    for statement in ("CREATE ROLE teme LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS",
                      "CREATE DATABASE app_verify OWNER teme", "ALTER SCHEMA public OWNER TO teme"):
        if statement not in readme:
            problem(f"README.md must give the statement {statement}.")
    if "php artisan teme:deploy" not in readme:
        problem("README.md must give the release step, php artisan teme:deploy.")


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
