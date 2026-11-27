# Changelog

The installer has its own version. A change of Teme release is a new patch version that says which release it installs; a change to the installer itself is its own patch version (the middle number only for a real batch of new features). A change to the documentation alone needs no version. Each entry says whether the Compose file changed. A site keeps the release it was deployed with until you deploy a new tag.

## 1.0.0 — 2026-11-27

- Installs Teme 1.7.0.
- The first Compose file: `web`, `worker`, `worker-long` and `scheduler` from Teme's image, and `teme-db`, offered as a PostgreSQL 18 that Stackstead runs. `teme:deploy` runs as the deploy group's release step.
- Teme signs in as its own limited login, which the README says how to make once; `app_verify` is the spare database for Teme's weekly test restore.
- No plugin installer and no updater: Stackstead can't run a part as another user, and Teme's updater speaks to Dokploy only. The README says what to do instead.
