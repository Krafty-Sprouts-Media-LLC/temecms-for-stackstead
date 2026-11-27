# TemeCMS for Stackstead

Install [Teme](https://github.com/temecms/teme) on [Stackstead](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead). Teme is a content management system built on Laravel and PostgreSQL. This repository holds one Compose file, [`compose/teme.yml`](compose/teme.yml), which you import into a Stackstead environment. It makes four parts from Teme's image, which is public, and a PostgreSQL 18 that Stackstead runs and backs up:

| Part | What it does |
|---|---|
| `web` | The site and the admin, on port 8080. |
| `worker` | The default queue: emails, image sizes, imports. |
| `worker-long` | The long jobs' queue. |
| `scheduler` | Every timed job, Teme's own backups among them. |
| `teme-db` | PostgreSQL 18, run by Stackstead. |

It installs Teme 1.7.0. These instructions follow Stackstead's own guides: *Import a Compose file*, *Run an app*, *Databases*, *Domains and HTTPS*, *Mail* and *Backups*.

## What you need

- A Stackstead server that shows **Online**, with ports 80 and 443 open. Teme's image is built for amd64, so not an arm64 server.
- To be an **owner or admin** of the workspace: you make a managed database and connect to it.
- The `stackstead` command on your computer, signed in with a personal token (Stackstead's *Databases* guide, *Connect from your computer*), and `psql`.
- About 4 GB of memory free on the server: the parts' limits add up to 3.75 GB, and the database's to 512 MB. Most of it is a ceiling, not what the site uses.

## Install

### 1. Make the project

In Stackstead, open **Projects**, **New project**, name it (for example `Blog`), and add an environment called `production` on your server.

### 2. Make the secrets

On your computer, make two random values. Keep the first somewhere safe: it opens everything Teme encrypts, and a site restored without it loses its saved keys and passwords.

With Python 3 and this repository: `python3 scripts/make_secrets.py` prints both.

Or on Linux or macOS:

```sh
echo "TEME_APP_KEY=base64:$(openssl rand -base64 32)"
echo "TEME_DB_PASSWORD=$(openssl rand -hex 32)"
```

Or in Windows PowerShell:

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); "TEME_APP_KEY=base64:" + [Convert]::ToBase64String($b)
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); "TEME_DB_PASSWORD=" + (-join ($b | ForEach-Object { $_.ToString('x2') }))
```

### 3. Import the Compose file

1. On the project page, with `production` chosen, choose **Import Compose file**.
2. Paste the whole of [`compose/teme.yml`](compose/teme.yml) and choose **Check the file**.
3. Under **Services it will make**, set `teme-db` to **Becomes: Managed database** (PostgreSQL 18).
4. Choose **Import, staged**.

The report says the four Teme parts get `APP_URL`, `APP_KEY` and `DB_PASSWORD` from variables you set in Stackstead. That is the next step.

### 4. Set the three Shared variables

On the project page, under **Shared variables** for `production`, add each of these with **Secret** ticked, then **Stage variable**:

| Name | Value |
|---|---|
| `TEME_URL` | The site's address, with `https://`. Use the temporary address Stackstead gives `web` (for example `https://web.203-0-113-7.sslip.io`) until your own domain is set up. |
| `TEME_APP_KEY` | The `base64:…` value from step 2. |
| `TEME_DB_PASSWORD` | The 64-character value from step 2. |

A deploy is blocked until all three are set.

### 5. Start the database, and make Teme's login

Teme never signs in as the database's owner, because that login is a PostgreSQL superuser and Teme refuses to run as one: a flaw anywhere in a site must not reach the whole server. So you make Teme's own login once, by hand.

1. Open `teme-db` and deploy it on its own. It starts new and empty.
2. On your computer, open a tunnel, and leave it running:

   ```sh
   stackstead db connect teme-db
   ```

   It prints an address such as `postgresql://app:<password>@localhost:5432/app`. Owners and admins can see the password with **Reveal password** on `teme-db`'s settings.
3. In a second terminal, connect with that address to the database `postgres` (not `app`), and run these statements, with your `TEME_DB_PASSWORD` in place of `PASTE-TEME_DB_PASSWORD`:

   ```sh
   psql "postgresql://app:<password>@localhost:5432/postgres"
   ```

   ```sql
   CREATE ROLE teme LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD 'PASTE-TEME_DB_PASSWORD';
   ALTER DATABASE app OWNER TO teme;
   CREATE DATABASE app_verify OWNER teme TEMPLATE template0 ENCODING 'UTF8';
   REVOKE ALL ON DATABASE app_verify FROM PUBLIC;
   \c app
   ALTER SCHEMA public OWNER TO teme;
   ```

4. Close `psql` and the tunnel.

Teme keeps its data in the database `app`, which Stackstead backs up every night and can take back to any second of the last 7 days. `app_verify` is the spare database Teme's weekly test restore empties and fills; never keep anything of yours there.

### 6. Put the four parts in one deploy group, with the release step

The four Teme parts always run the same release, and the database is brought up to date once, before any of them starts.

1. Open `web`, **Deploy behaviour**, give the group a name (`teme`) and choose **Make a group**. Add `worker`, `worker-long` and `scheduler` to it.
2. Under **Release step**, enter:

   ```sh
   php artisan teme:deploy
   ```

   and choose **Set release step**.

### 7. Settings the file can't carry

- **Health checks**: keep the ones the file gives (**command: exits with 0**). `web`'s runs `teme-healthcheck`, which asks `/up` on `localhost`. Teme answers `/up` only for its own address or `localhost`, and Stackstead's **http** check sends the container's IP as the Host ([#727](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/727)), so an http check fails on a site that works.
- **`scheduler`, Settings, Resources & copies**: turn on **One copy at a time**, so two schedulers never run side by side during a deploy. Keep it at one copy.
- **Mail**: for `web`, `worker`, `worker-long` and `scheduler`, open **Settings, Variables** and turn on **Use the workspace's mail** (Stackstead's *Mail* guide). Without mail, Teme writes password resets, invitations and backup alerts to its log instead of sending them.

### 8. Deploy

Deploy the environment from the staged changes bar. The deploy runs the release step, which migrates the empty database; then the four parts start.

### 9. Make the first account

Open the deployment's log: the release step's output ends with the setup page's address and a setup code. Open the address, enter the code, and fill in the form. You are signed in as the site's administrator, and the site opens to readers.

## Your own domain

1. Open `web`, **Settings, Domains**, add your domain, and point its A record at the server (or let Cloudflare do it, as Stackstead's *Domains and HTTPS* guide says).
2. Change the Shared variable `TEME_URL` to the same address, with `https://`.
3. Deploy.

Teme makes every address from `TEME_URL`, so nothing in your content changes.

## Updates

Teme's admin shows new releases under **Tools › Updates**. On Stackstead its **Update** button can't update the site itself: it says to update from the host's panel. To update:

1. Read the release notes. If a release needs maintenance mode, they say so.
2. Open `web`'s menu, **Deploy a tag**, and type the new release, for example `1.7.1` (no `v`). The deploy group deploys together: the release step backs up when it must and migrates, while the old release keeps serving; then the new parts start.
3. If the release step stops with *Nothing was changed. Run php artisan down…*, that release needs maintenance mode: open a terminal in `web`, run `php artisan down`, deploy again, then `php artisan up`.

If something goes wrong, **Roll back** in `web`'s Deployments runs the release before. Teme's migrations only add, so the older release runs on the newer database; a release that can't be rolled back this way says so in its notes.

This repository moves to each new Teme release (see [CHANGELOG.md](CHANGELOG.md)). A site you have installed keeps its own release until you deploy a new tag.

## Backups

Two kinds, and you can use both.

- **Stackstead's own** (its *Backups* guide): once a storage is added, `teme-db` is dumped every night and can go back to any second of the last 7 days, and the `media` and `page-cache` volumes are copied with the parts. Stackstead also tests a restore each week.
- **Teme's own** (Teme's [Backups](https://github.com/temecms/teme/blob/main/docs/guides/operators/backups.md) guide): set up in the admin, run by the scheduler with restic, with a weekly test restore into `app_verify`. This is what you need to move the site to another platform.

**After a Stackstead restore of `teme-db`**: Stackstead restores a dump without its owners, so the tables come back owned by `app`, and Teme's next deploy stops, naming a table that belongs to another role. Give them back to Teme, in a tunnel as in step 5, connected to `app`:

```sql
ALTER SCHEMA public OWNER TO teme;
DO $$
DECLARE r record;
BEGIN
    -- Tables, views and materialized views first: a table takes its own sequences with it.
    FOR r IN SELECT c.relname, c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p', 'v', 'm') AND pg_get_userbyid(c.relowner) <> 'teme'
    LOOP
        EXECUTE format('ALTER %s public.%I OWNER TO teme',
            CASE r.relkind WHEN 'v' THEN 'VIEW' WHEN 'm' THEN 'MATERIALIZED VIEW' ELSE 'TABLE' END, r.relname);
    END LOOP;
    -- Then any sequence no table owns.
    FOR r IN SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'public' AND c.relkind = 'S' AND pg_get_userbyid(c.relowner) <> 'teme'
    LOOP
        EXECUTE format('ALTER SEQUENCE public.%I OWNER TO teme', r.relname);
    END LOOP;
END $$;
```

Then deploy again: the release step's check passes once every table is Teme's.

A restore to a second in time, or a test copy's **Apply**, brings back the roles as they were, and needs nothing.

## Moving from the Dokploy installer

Stackstead's *Move from Dokploy* makes a Compose stack but doesn't copy its volumes yet, so move the site with Teme's own backup:

1. On the Dokploy site, set up Teme's backups to an S3 place (if they aren't), and take one: **Tools › Backups**. Note the release it runs, and its `APP_KEY` (on Dokploy's Environment tab).
2. Install on Stackstead as above, at the **same release** (step 2's `TEME_APP_KEY` is the Dokploy site's `APP_KEY`, not a new one; deploy with **Deploy a tag** set to that release).
3. Open a terminal in `web` and restore, naming the same place (Teme's [Restoring and moving](https://github.com/temecms/teme/blob/main/docs/guides/operators/restore-and-moving.md) lists the options):

   ```sh
   php artisan teme:backup:restore --place=offsite --kind=s3 --bucket=my-backups
   php artisan teme:backup:restored site
   ```

4. Add the domain on `web`, set `TEME_URL` to it, deploy, and point the domain's DNS at the Stackstead server. Then stop the site on Dokploy.

## What Stackstead doesn't do yet, and what this installer does instead

| What Teme needs | What Stackstead does now | What this installer does |
|---|---|---|
| A database login that isn't a superuser | A managed PostgreSQL's login, and each linked part's, acts as its owner, a superuser | You make Teme's login once (step 5), from Teme's *The database* guide, through Stackstead's documented tunnel. The parts aren't linked to `teme-db`, so Stackstead's `DATABASE_URL` never replaces it. |
| A spare database for the weekly test restore | One database per managed PostgreSQL | `app_verify`, made in step 5. |
| Plugins and themes installed from the admin: Teme's installer runs as its own user, the only one that may write the extensions folder | A part can't run as another user (the import accepts `user:` and drops it) | No installer part. The admin's plugin and theme installs are off; the plugins and themes in Teme's image work. |
| Updates from the admin's **Update** button | Teme's updater speaks to Dokploy only | Update with **Deploy a tag** (above). |
| The image pinned by digest | The import reads an image as name and tag only | The file pins the exact tag; `meta.json` records the release's digest, and `python3 scripts/check.py --registry` checks the tag still points at it. |
| Its secrets generated at install | Import Compose file makes none | You make two in step 2. |
| One scheduler, mail | Not read from a Compose file | Set by hand in step 7. |
| A restore that keeps the tables' owner | A dump restore drops owners | Two statements after a restore (Backups, above). |
| Moving a Compose stack's data from Dokploy | Not yet | Teme's own backup and restore (above). |

Each gap is a Stackstead issue: the superuser login [#740](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/740), a second database [#733](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/733), only `app` dumped [#742](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/742), owners dropped on restore [#743](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/743), running a part as a user [#731](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/731), read-only volumes [#730](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/730), reading a deploy's result [#735](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/735), digests [#744](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/744), `${NAME:-default}` [#745](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/745), generated secrets [#746](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/746), settings in the file [#747](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/747), moving a stack's volumes [#748](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/748), a step before the release step [#732](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/732), the http check's Host [#727](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/727).

Two more things to know:

- **The server must be amd64.** Teme's image is built for amd64 only, and Stackstead refuses it on an arm64 server.
- **No maintenance step before the release step** ([#732](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/732)). A release that needs maintenance mode needs `php artisan down` by hand, as *Updates* says.

The release step runs in the first part of the group, `web`, with `web`'s volumes, for at most 30 minutes. So `teme:deploy` can back up the media and clear the shared page cache; keep `web` first in the group.

### Not proved on a real server yet

- **Which address Stackstead's proxy reaches `web` from.** Teme believes `X-Forwarded-Proto` and `X-Forwarded-For` only from private addresses (`TRUSTED_PROXIES=private`). If the admin sends you to `http://` addresses, set `TRUSTED_PROXIES` to the proxy's address as a Shared variable (Teme's [Proxies and HTTPS](https://github.com/temecms/teme/blob/main/docs/guides/operators/proxies-and-https.md)).

## Your site's settings

Any Teme setting in Teme's [Configuring Teme](https://github.com/temecms/teme/blob/main/docs/guides/operators/configure.md) can be added as a Shared variable of the environment, and reaches every part after the next deploy. Give every part the same media settings (`MEDIA_*`): a worker writing images where `web` doesn't read breaks every image. `TEME_GITHUB_TOKEN` (optional, it only raises GitHub's limit when Teme asks for new releases) belongs on `scheduler`'s own variables, not the shared ones.

Valkey isn't needed: on one server Teme's page cache is files that `web` serves itself. For several servers, add a Redis part, link it to the four Teme parts (Teme reads its `REDIS_URL`), and set `PAGE_CACHE_DRIVER=redis` on each part's own variables.

Each part's limits, from the file:

| Part | CPUs | Memory |
|---|---|---|
| `web` | 1 | 1 GB |
| `worker` | 0.5 | 768 MB |
| `worker-long` | 0.5 | 1.5 GB |
| `scheduler` | 0.25 | 512 MB |

Change them in each part's **Settings, Resources & copies**. `web` runs at most 10 PHP workers (`PHP_FPM_PM_MAX_CHILDREN`), which fit in 1 GB; raise it by about 10 for each extra gigabyte. `worker` runs as many queue workers as `TEME_QUEUE_WORKERS` says (1 to 8), each needing about 512 MB.

## Licence

MIT, as Teme. See [LICENSE](LICENSE).
