# TemeCMS for Stackstead

Install [Teme](https://github.com/temecms/teme) on [Stackstead](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead). Teme is a content management system built on Laravel and PostgreSQL. This repository holds one Compose file, [`compose.yml`](compose.yml), at its top, which you import into a Stackstead environment. It makes six parts from Teme's image, which is public, and a PostgreSQL 18 that Stackstead runs and backs up:

| Part | What it does |
|---|---|
| `web` | The site and the admin. Stackstead's proxy serves it, on its port 8080. |
| `worker` | The default queue: emails, image sizes, imports. |
| `worker-long` | The long jobs' queue. |
| `scheduler` | Every timed job, Teme's own backups among them. One copy at a time. |
| `installer` | Installs the plugins and themes asked for from the admin, as its own user. One copy at a time. |
| `updater` | Carries out an update asked for with the admin's **Update** button, through Stackstead's deploy API. One copy at a time. |
| `teme-db` | PostgreSQL 18, run by Stackstead. |

It installs Teme 1.24.1, pinned by its tag and digest. These instructions follow Stackstead's own guides, which are in its repository (all of them: [docs](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/tree/main/docs/site/src/content/docs)): [Add an app](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/add-an-app.md), [Run an app](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/run-an-app.md), [Databases](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/databases.md), [Domains and HTTPS](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/domains.md), [Mail](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/mail.md) and [Backups](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/blob/main/docs/site/src/content/docs/backups.md).

## What you need

- A Stackstead server that shows **Online**, with ports 80 and 443 open. It must be **amd64**: Teme's image is built for amd64 only, and Stackstead refuses it on an arm64 server.
- To be an **owner or admin** of the workspace: you make a managed database.
- About 2.9 GB of memory free on the server for the file's limits, the database's 256 MB among them (install step 3). Most of it is a ceiling, not what the site uses: an idle site uses about 520 MB. A busy site needs more.

## Install

Install with Stackstead's **Add an app**, from this repository. Stackstead 1.12.3 or later reads `compose.yml` and makes the seven parts from it, and nothing else: every part runs Teme's image, so nothing is built. On an older Stackstead, check the memory each part gets before you deploy (step 3).

### 1. Choose the repository

In Stackstead, choose **New**, then **App** (or **Add an app** on the **Apps** page). Under **Where its code is**, keep **GitHub** and choose `temecms/temecms-for-stackstead`. Stackstead's GitHub app must be added to the `temecms` organisation (**Settings, GitHub**, **Add an account or organisation**); if it was made for one organisation only, make it public on GitHub first (Stackstead [#1690](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/1690)).

### 2. Check what it read

Under **Read just now** it says it found a Compose file with 7 services, and that every part runs an image, so nothing is built here. Under **What it is**:

- `web`, **Public**: the site and the admin, on port 8080.
- `worker`, `worker-long`, `scheduler`, `installer` and `updater`, **Private**.
- **PostgreSQL 18**, **Run by Stackstead**: backed up every night. Leave **Run it as a plain part** off.

If it also offers a part built by Railpack, with a port to fill, leave the page and don't deploy: there is no code in this repository to build (Stackstead [#1686](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/1686)).

### 3. Memory

Each part starts with the limit the file gives it: `web` 768 MB, `worker` 256 MB, `worker-long` 512 MB, `scheduler` 512 MB, `installer` 512 MB and `updater` 128 MB. Give the database 256 MB when you choose its size. That is about 2.9 GB in all. These sizes were measured on a site of 200 posts, 20 pages and 200 photos, with ten people signing in at once, a plugin install and a backup, and nothing ran out of memory. They are ceilings, not what an idle site uses, but Stackstead keeps that much room for the app on the server.

Teme works out `web`'s PHP workers from its memory: 4 in 768 MB, 6 in 1 GB. Each signs in one person at a time, with 64 MB for the password's hash. The queue workers restart themselves between jobs before they reach their limit (`--memory=192` on `worker`, `--memory=384` on `worker-long`), so change that number with the limit.

**For a busy site**, raise these in each part's **Settings, Resources & copies**:

- `web` to 1 GB (6 PHP workers), when several editors sign in or work at once, or crawlers or the Fediverse ask for many pages the cache doesn't hold.
- `worker-long` to 1 GB, when photos are larger than a 24-megapixel camera's: one of those takes it to about 320 MB.
- The database to 512 MB, or 1 GB once the site holds many thousands of posts.
- `scheduler` to 768 MB, once the media holds many thousands of photos: a backup's memory grows with the number of files.

More memory doesn't make sign-ins faster. Signing ten people in at once keeps `web`'s 1 CPU busy, and each then takes 7 to 12 seconds, at 768 MB as at 1 GB.

### 4. Variables and the release step

- **The panel's address** needs nothing from you. The updater's `TEME_STACKSTEAD_URL` is `STACKSTEAD_PANEL_URL`, the address you open Stackstead's dashboard at, which Stackstead gives every part and lists under **Set by Stackstead**. Add an app asks for no variable.
- **Teme's own address** needs nothing from you. The file sets Teme's `APP_URL` to `PUBLIC_URL`, which Stackstead fills at each deploy with `web`'s main address: its temporary address (for example `https://web.203-0-113-7.sslip.io`) until you add your own domain. Every part of the app gets `web`'s.
- **`APP_KEY`**, the key that opens everything Teme encrypts, is made by Stackstead.
- **Release step:** `php artisan teme:deploy`, read from the file. Leave it as it is.

Every part is linked to the database. Each signs in with its own user, which isn't a superuser and acts as the role that owns the tables, so every part shares them. The scheduler, the installer and the updater run one copy at a time, and the installer runs as its own user, `9990`.

### 5. Deploy

Choose **Deploy**. The database starts first. Then the release step migrates the empty database in a copy of `web`, and the six Teme parts start.

**Keep `APP_KEY`.** Copy it from the app's **Variables** (owners and admins can **Reveal** it) into your password manager. A site restored without it loses every key and password it saved.

### 6. Mail and web's health check

Once it is added, change these, then deploy again:

- For `web`, `worker`, `worker-long` and `scheduler`, open **Settings, Variables** and turn on **Use the workspace's mail** (Stackstead's *Mail* guide). Leave it off for `installer` and `updater`. Without mail, Teme writes password resets, invitations and backup alerts to its log instead of sending them.
- On `web`, open **Settings, Health check** and choose **http: a path answers**, path `/up`, port `8080`. A Compose file can only give a command check, which the file does, and which works too; the http check is Stackstead's way for a site. The other parts keep their command checks: they have no web side.

### 7. Make the first account

Open the first deployment's log: the release step's output ends with the setup page's address and a setup code. Open the address, enter the code, and fill in the form. You are signed in as the site's administrator, and the site opens to readers.

### 8. Switch on the Update button

The updater needs a **deploy token**: a key that lets it deploy the site's own deploy group, `teme`, and nothing else (no settings, no logs, no other app).

1. In Stackstead, open **Settings, API tokens**, and choose **New token**.
2. Under **Kind**, choose **Deploy**. Name it after the site, for example `teme updater`. Under **What it may deploy**, choose the group: `Group: web, worker, worker-long, scheduler, installer, updater (your app / production)`. Choose when it **Expires** (**Never**, or a number of days), then **Create token**.
3. Copy the token, which starts with `ss_d_`. Stackstead shows it once.
4. In Teme's admin, open **Settings › Updates**, paste it as the **Stackstead deploy token**, and save. Teme asks for your password again, and keeps the token encrypted.

Settings › Updates says when the panel's address can't be reached, or when the token is wrong or isn't a deploy token for the group. Instead of pasting it in the admin, you can set it as `TEME_STACKSTEAD_TOKEN`, marked **Secret**, on the **`updater` part's own Variables**; a token set there wins over the pasted one. Never set it as a Shared variable: the other parts set it empty, so it would reach no one, and it belongs to the updater alone.

A deploy token stops working if the person who made it leaves the workspace or becomes a viewer. Make a new one then, and paste it again.

## Your own domain

1. Open `web`, **Settings, Domains**, add your domain, and point its A record at the server (or let Cloudflare do it, as Stackstead's *Domains and HTTPS* guide says).
2. Check that it is the **main** address: your first domain is, by itself; otherwise choose **Make main** in its row.
3. Deploy. `PUBLIC_URL`, and with it Teme's address, follows the main address at each deploy.

Teme makes every address from its own address, so nothing in your content changes. Links already sent out, in emails or feeds, keep the address they were sent with; the temporary address redirects to the main one, so they still work.

## Updates

Teme's admin shows new releases under **Tools › Updates**, and a banner says when one is out. Read the release notes first: if a release needs maintenance mode, they say so (step 3 below).

**From the admin.** With the deploy token saved (install step 7), choose **Tools › Updates › Update to …**. Teme asks for your password again, records the request, and emails every administrator. Within a minute the updater asks Stackstead to deploy the new release's tag to the deploy group, and Tools › Updates shows each step as Stackstead takes it: the release step (which backs up when it must, and migrates) while the old release keeps serving, then the six parts on the new release. If the new release isn't healthy, the updater deploys the old release's tag again, and the page says so. The deployment also shows in `web`'s **Deployments** in Stackstead, as started by the token.

**By hand, to choose a version yourself.** Open `web`'s menu, **Deploy a tag**, and type the release, for example `1.13.1` (no `v`). The deploy group deploys together, the same way. Use it to move to a release the admin doesn't offer, or when the Update button can't run.

Either way, a tag replaces the digest the file pinned: the parts run what that tag points at.

1. Read the release notes.
2. Update from the admin, or deploy the tag by hand.
3. **A release that needs maintenance mode:** before updating, open `web`'s **Settings** and set **Before the release step** to `php artisan down` and **After each deploy** to `php artisan up`. The after-step runs even when the deploy fails, so the site always comes back; pages are served from the page cache meanwhile. Clear both once the release is out, or every deploy takes the site down for a moment. Teme's image already keeps maintenance mode in its database, so every copy sees it.

If something goes wrong after an update that succeeded, **Roll back** in `web`'s Deployments runs the release before, or Tools › Updates offers **Roll back** as an update to the release before. Teme's migrations only add, so the older release runs on the newer database; a release that can't be rolled back this way says so in its notes.

This repository moves to each new Teme release (see [CHANGELOG.md](CHANGELOG.md)). A site you have installed keeps its own release until you deploy a new tag.

## Backups

Two kinds, and you can use both.

- **Stackstead's own** (its *Backups* guide): once a storage is added, `teme-db` is dumped every night and can go back to any second of the last 7 days. The `media`, `page-cache` and `extensions` volumes are copied with the parts. Stackstead also tests a restore each week. After a restore, Stackstead gives the tables back to the role that owns them by itself.
- **Teme's own** (Teme's [Backups](https://github.com/temecms/teme/blob/main/docs/guides/operators/backups.md) guide): set up in the admin, run by the scheduler with restic. This is what you need to move the site to another platform. The release step runs with `web`'s volumes, so the backup Teme takes before a migration holds the media too.

### Teme's weekly test restore (optional)

Teme can prove its backups each week by restoring one into a spare database. Stackstead doesn't make a second database yet ([#733](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/733)). Until it does, Teme's backup screen stays amber, which is safe. To turn it on, make the database and a login for it once:

1. On your computer, with the `stackstead` command signed in (Stackstead's *Databases* guide, *Connect from your computer*), open a tunnel and leave it running: `stackstead db connect teme-db`. It prints the address to use; owners and admins see the password with **Reveal password** on `teme-db`.
2. Connect to the database `postgres` with `psql`, and run this, with a long random password of letters and digits in place of `PASTE-A-PASSWORD`:

   ```sql
   CREATE ROLE teme_verify LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE IN ROLE app_data PASSWORD 'PASTE-A-PASSWORD';
   ALTER ROLE teme_verify SET role = app_data;
   CREATE DATABASE app_verify OWNER app_data TEMPLATE template0 ENCODING 'UTF8';
   REVOKE ALL ON DATABASE app_verify FROM PUBLIC;
   GRANT CONNECT ON DATABASE app_verify TO app_data;
   ```

3. In the app's **Variables**, add four variables shared by every part (**Goes to** all of them): `TEME_VERIFY_DATABASE` = `app_verify`, `TEME_VERIFY_DB_HOST` = `teme-db`, `TEME_VERIFY_DB_USERNAME` = `teme_verify`, and `TEME_VERIFY_DB_PASSWORD` = the password, marked **Secret**. Deploy.

Teme empties `app_verify` before and after each test, so never keep anything of yours there. It never uses the site's own `DATABASE_URL` for it, and it refuses a database whose name doesn't end in `_verify`.

## Moving from the Dokploy installer

Stackstead's *Move from Dokploy* can copy a Compose stack's volumes. But the Dokploy installer's PostgreSQL is part of its stack, and this installer uses a database Stackstead runs. So move the site with Teme's own backup, which carries both:

1. On the Dokploy site, set up Teme's backups to an S3 place (if they aren't), and take one: **Tools › Backups**. Note the release it runs, and its `APP_KEY` (on Dokploy's Environment tab).
2. Install on Stackstead as above, but don't make the first account. Then set `APP_KEY` in the app's **Variables** to the Dokploy site's, in place of the one Stackstead made, and deploy with **Deploy a tag** set to the Dokploy site's release.
3. Open a terminal in `web` and restore, naming the same place (Teme's [Restoring and moving](https://github.com/temecms/teme/blob/main/docs/guides/operators/restore-and-moving.md) lists the options):

   ```sh
   php artisan teme:backup:restore --place=offsite --kind=s3 --bucket=my-backups
   php artisan teme:backup:restored site
   ```

4. Reinstall from the admin any plugin or theme the site had installed from its admin: Teme's backups don't hold the extensions folder.
5. Add the domain on `web`, check that it is the main address, deploy, and point the domain's DNS at the Stackstead server. Then stop the site on Dokploy.

## What Stackstead doesn't do yet

| What Teme needs | What this installer does |
|---|---|
| A spare database for the weekly test restore ([#733](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/733)) | Left off; you can make it once by hand, above. |
| The plugin installer checks installed plugins before the site starts ([#881](https://github.com/Krafty-Sprouts-Media-LLC/Stackstead/issues/881)) | Stackstead starts a group's parts together, so on an update `web` may start a moment before the installer has checked the installed plugins and themes against the new release. A first install has none, so it only matters on updates of a site with plugins installed from the admin. |

Stackstead doesn't yet report each part's health to a deploy token, so after an update from the admin the workers, the scheduler and the installer count as healthy once Stackstead says the deployment succeeded; the site itself must still answer on the new release before the update counts as done.

## Your site's settings

Any Teme setting in Teme's [Configuring Teme](https://github.com/temecms/teme/blob/main/docs/guides/operators/configure.md) can be added in the app's **Variables**, shared by every part (**Goes to** all of them), and reaches every part after the next deploy. The media settings (`MEDIA_*`) are already named in the file, so a Shared value reaches the four site parts, and the installer keeps the bucket's keys out. `TEME_GITHUB_TOKEN` (optional; it only raises GitHub's limit when Teme asks for new releases) belongs on `scheduler`'s own variables.

Stackstead's proxy reaches `web` from a private address, and sends `X-Forwarded-Proto`, `X-Forwarded-For` and `X-Forwarded-Host`, which Teme believes from private addresses as it is. Behind Cloudflare's proxy, read Teme's [Cloudflare](https://github.com/temecms/teme/blob/main/docs/guides/operators/cloudflare.md) guide.

Valkey isn't needed: on one server Teme's page cache is files that `web` serves itself. For several servers, add a Redis part, link it to the Teme parts (Teme reads its `REDIS_URL`), and set `PAGE_CACHE_DRIVER=redis` on each part's own variables.

Each part's limits, from the file:

| Part | CPUs | Memory |
|---|---|---|
| `web` | 1 | 768 MB |
| `worker` | 0.5 | 256 MB |
| `worker-long` | 0.5 | 512 MB |
| `scheduler` | 0.25 | 512 MB |
| `installer` | 0.5 | 512 MB |
| `updater` | 0.25 | 128 MB |

Change them in each part's **Settings, Resources & copies**. Teme works out how many PHP workers `web` runs from its memory (4 in 768 MB, 6 in 1 GB): the file sets `PHP_FPM_PM_MAX_CHILDREN` empty on `web` for that, since Teme's image would otherwise run 20. Keep a memory limit on `web`: with none, the empty value stays empty and `web` doesn't start. To choose the number yourself, set it on `web`'s **Variables**, allowing about 144 MB for each worker. `worker` runs as many queue workers as `TEME_QUEUE_WORKERS` says (1 to 8), or, when it isn't set, one for each 512 MB of its memory, so one in 256 MB.

## Licence

MIT, as Teme. See [LICENSE](LICENSE).
