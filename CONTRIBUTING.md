# Contributing

## What this repository holds

| File | What it is |
|---|---|
| `compose/teme.yml` | The Compose file people import into Stackstead. |
| `meta.json` | The installer's own version, the Teme release it installs, and that release's image digest. |
| `scripts/check.py` | Checks the installer before it is published. |
| `scripts/bump.py` | Moves the installer to a new Teme release. |
| `scripts/make_secrets.py` | Prints new secrets for a person installing. |

## The rules the Compose file keeps

Stackstead's Import Compose file refuses a whole file for a key it doesn't know, accepts some keys without carrying them over, fills only plain `${NAME}`, and reads an image as name and tag. `scripts/check.py` holds the file to that:

- only the keys the import carries over: `image`, `command`, `environment`, `volumes`, `ports`, `healthcheck`, `stop_grace_period`, `deploy`;
- `${NAME}` only for the three Shared variables a person sets, never `${NAME:-default}`, and never a name the service itself sets;
- an exact tag, never a digest or `latest`; the digest lives in `meta.json`;
- no `depends_on`: it would link a part to `teme-db`, and the `DATABASE_URL` that brings would replace Teme's own login.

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
