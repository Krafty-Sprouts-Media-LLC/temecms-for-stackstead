# Contributing

## What this repository holds

| File | What it is |
|---|---|
| `compose.yml` | The Compose file people import into Stackstead. |
| `meta.json` | The installer's own version, the Teme release it installs, and that release's image digest. |
| `scripts/check.py` | Checks the installer before it is published. |
| `scripts/bump.py` | Moves the installer to a new Teme release. |

## The rules the Compose file keeps

Stackstead's Import Compose file refuses a whole file for a key it doesn't know, and reports the keys it accepts but doesn't carry over. `scripts/check.py` holds the file to what Teme needs from it:

- only keys the import carries over as written: `image`, `command`, `entrypoint`, `user`, `environment`, `volumes` (with `:ro`), `ports`, `healthcheck`, `stop_grace_period`, `deploy`, `depends_on`, and the `x-stackstead` block;
- `web` first, since the release step runs in a copy of the deploy group's first part, with its volumes;
- every Teme part linked to `database` through `depends_on`, and none setting `DB_*` or `DATABASE_URL` itself;
- `APP_URL` set to `${PUBLIC_URL}`, which Stackstead fills with `web`'s main address; the updater's `TEME_STACKSTEAD_URL` set to `${STACKSTEAD_PANEL_URL}`, the panel's address Stackstead gives every part, and `${APP_KEY}` the only other required variable (the import makes `APP_KEY`), and each media setting with its default. Not `${TEME_URL:-${PUBLIC_URL}}`: Stackstead's deploy doesn't fill a reference nested in a default;
- every Teme image pinned as `name:tag@digest`, the digest the one in `meta.json`;
- the installer alone writes `extensions`, as user 9990 with its own entrypoint, and its own empty values keep the bucket's keys, the mail password and the GitHub token out of it.

## Making a change

1. Change the file.
2. Run the checks:

   ```sh
   python3 -m unittest discover -s tests
   python3 scripts/check.py --registry
   ```

3. Give the installer a new version in `meta.json` and open `CHANGELOG.md` with it and the date it lands on main, saying whether the Compose file changed.

The checks need Python 3.11 or later and Docker Compose; `--registry` needs `docker buildx`.

## Moving to a new Teme release

`python3 scripts/bump.py 1.7.1 sha256:<digest>` sets the release in the Compose file, `meta.json` and the README, and adds the changelog entry. `docker buildx imagetools inspect ghcr.io/temecms/teme:1.7.1` gives the digest. The **follow-teme** workflow does this each day and opens a pull request.

The workflow needs a `FOLLOW_TEME_TOKEN` secret (a fine-grained token with Contents and Pull requests: write on this repository): a pull request opened with the workflow's own token starts no other workflow, so its checks would never run.
