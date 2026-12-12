# Changelog

The installer has its own version. A change of Teme release is a new patch version that says which release it installs; a change to the installer itself is its own patch version (the middle number only for a real batch of new features). A change to the documentation alone needs no version. Each entry says whether the Compose file changed. A site keeps the release it was deployed with until you deploy a new tag.

## 1.2.13 — 2026-12-12

### Changed (the Compose file changed)

- The PostgreSQL part is called `database`, not `teme-db`. It can't collide with another app's database: Stackstead gives every environment its own private network, where parts reach each other by name, and drops any shared network a Compose file asks for. The other parts reach it as `database`, and `stackstead db connect database` opens it.

## 1.2.12 — 2026-12-11

- Installs Teme 1.24.5.

## 1.2.11 — 2026-12-11

- Installs Teme 1.24.1.

## 1.2.10 — 2026-12-11

### Changed (the Compose file changed)

- The updater's `TEME_STACKSTEAD_URL` is `${STACKSTEAD_PANEL_URL}`, the panel's own address, which Stackstead 1.12.3 and later gives every app part. Add an app no longer asks for it, so a new install has no variable to type. A site already installed keeps the value it was given; to follow the panel's address from now on, set the updater's `TEME_STACKSTEAD_URL` to `${STACKSTEAD_PANEL_URL}` on its **Variables**.

## 1.2.9 — 2026-12-10

- Installs Teme 1.24.0.

## 1.2.8 — 2026-12-10

- Installs Teme 1.23.2.

## 1.2.7 — 2026-12-10

### Changed (the Compose file changed)

- Each part's memory follows what Teme was measured to use (Stackstead's reports in `docs/measurements`, #1619): `web` 768 MB (was 1 GB), `worker` 256 MB (was 768 MB), `worker-long` 512 MB (was 1.5 GB), `installer` 512 MB (was 1 GB), `updater` 128 MB (was 256 MB); `scheduler` stays at 512 MB. With a 256 MB database that is about 2.9 GB in all, not 5.5 GB. The README says what a busy site needs.
- The queue workers restart themselves between jobs before their new limits: `--memory=192` on `worker`, `--memory=384` on `worker-long` (both were 512).
- `web` sets `PHP_FPM_PM_MAX_CHILDREN` empty, so Teme really works out its PHP workers from its memory: 4 in 768 MB. Left unset, as in 1.2.6, Teme's image runs 20, which took `web` to 828 MB of its 1 GB with ten people signing in. Keep a memory limit on `web`: with none, the value stays empty and `web` doesn't start.
- A site keeps its old limits until it is deployed from this tag.

## 1.2.6 — 2026-12-10

### Changed (the Compose file changed)

- `web` no longer pins 10 PHP workers. Teme 1.23.1 works them out from `web`'s memory limit: 6 in the default 1 GB, 2 in 512 MB, more when you raise it. A `PHP_FPM_PM_MAX_CHILDREN` you set on `web`'s **Variables** still wins. A site keeps its workers until you deploy this tag.

## 1.2.5 — 2026-12-10

- Installs Teme 1.23.1.

## 1.2.4 — 2026-12-10

### Changed (only the Compose file's comments changed)

- The repository is now `temecms/temecms-for-stackstead`, beside Teme's image, so Stackstead's **Add an app** sees that every part runs the owner's image and builds nothing: no Railpack part beside the seven (Stackstead #1686). GitHub sends the old address here.
- The README installs with **Add an app**, the only way into today's Stackstead, which has no projects to import into first. It says what Add an app should show, the memory each part gets with a small site's sizes, and that `TEME_STACKSTEAD_URL` is the one variable to give.

## 1.2.3 — 2026-12-09

### Changed (the Compose file changed)

- Teme's address comes from Stackstead: every part sets `APP_URL` to `${PUBLIC_URL}`, `web`'s main address, which Stackstead fills at each deploy and gives every part of the deploy group. A new install deploys on its temporary address with nothing to type, and adding your own domain changes Teme's address at the next deploy. `TEME_URL` is gone; `TEME_STACKSTEAD_URL` is the only Shared variable to set.
- A site already installed keeps the file it was imported with and its `TEME_URL`, until it imports this one.

## 1.2.2 — 2026-12-09

### Changed (the Compose file moved; its contents did not change)

- The Compose file is now `compose.yml` at the top of the repository, not `compose/teme.yml`, so Stackstead's **Add an app** finds it instead of offering to build the repository with Railpack. Import a Compose file stays the way the README installs. A site already installed needs nothing.

## 1.2.1 — 2026-12-08

### Changed (the Compose file changed)

- Every Teme part gets `TRUSTED_PROXIES: private,cloudflare`, so Teme records visitors' real addresses (for comments, sign-in limits and the security log) instead of the proxy's. Behind the panel's proxy alone, `private` is enough.

## 1.2.0 — 2026-12-04

### Added (the Compose file changed)

- An `updater` part, for Teme 1.13.0 and later: the admin's **Update** button now updates a site on Stackstead. It deploys the new release's tag to the deploy group through Stackstead's deploy API, follows the deployment, and deploys the old tag again if the new release isn't healthy. It runs one copy at a time, mounts no volume, and has its health check off, so a crashed updater never makes Stackstead replace a site that works.
- `TEME_STACKSTEAD_URL`, the Stackstead panel's address, is a second Shared variable to set at install.
- A new install step: make a deploy token for the site's deploy group and paste it in Teme's **Settings › Updates**. The token is never written into the file, and every part but the updater sets `TEME_STACKSTEAD_TOKEN` empty.
- **Deploy a tag** stays the way to choose a version by hand.

## 1.1.2 — 2026-12-04

- Installs Teme 1.13.0.

## 1.1.1 — 2026-11-28

### Changed (the Compose file changed)

- `web` gives its port with `expose`, and no part has `ports:`: Stackstead's proxy publishes the site itself, and a published port written with a variable makes Stackstead refuse the whole file.
- The check refuses a `localhost` address in any value: Stackstead copies such values, and they override a linked database's address.
- The README installs through the app's ⋯ menu, **Import a Compose file**, not **Add an app**, which reads only a Compose file at the top of a repository. It also sets `web`'s **http** health check, and its gaps table lists only what is still true.

## 1.1.0 — 2026-11-28

- Installs Teme 1.8.1.

### Changed (the Compose file changed)

- Every part is linked to `teme-db` and signs in with the user Stackstead makes for it, which isn't a superuser. The hand-made login is gone.
- `APP_KEY` is made by the import. `TEME_URL` is the only setting you type.
- The deploy group, its release step, and one copy at a time for the scheduler come from the file (`x-stackstead`).
- The plugin installer is back: its own user (9990), its own entrypoint, the only part that writes the `extensions` volume, which the others mount read-only. Plugins and themes install from the admin again.
- The image is pinned by its tag and digest.
- The media settings are named in the file, with their defaults, so a Shared value reaches every site part and none of the bucket's keys reach the installer.
- The spare `app_verify` database is optional, with its own login; Teme's weekly test restore is off until you make it.

## 1.0.0 — 2026-11-27

- Installs Teme 1.7.0.
- The first Compose file: `web`, `worker`, `worker-long` and `scheduler` from Teme's image, and `teme-db`, offered as a PostgreSQL 18 that Stackstead runs. `teme:deploy` runs as the deploy group's release step.
- Teme signs in as its own limited login, which the README says how to make once; `app_verify` is the spare database for Teme's weekly test restore.
- No plugin installer and no updater: Stackstead can't run a part as another user, and Teme's updater speaks to Dokploy only. The README says what to do instead.
