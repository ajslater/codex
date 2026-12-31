# Codex

A comic archive browser and reader.

<img src="/img/logo.svg" alt="Codex logo" style="
height: 128px;
width: 128px;
border-radius: 128px;
" />

> [!WARNING]
>
> The Docker image has moved to
> [ghcr.io/ajslater/codex](https://github.com/ajslater/codex/pkgs/container/codex).
> The `docker.io/ajslater/codex` image is deprecated. It is republished from
> ghcr.io only so that Codex can warn you to switch. See
> [Migrating from Docker Hub](https://codex-comic-reader.readthedocs.io/DOCKER/#migrating-from-docker-hub).

## ✨ Features

### 📚 Library

- Reads **CBZ, CBR, CB7, CBT and PDF** comics.
- **Fastest bulk importer** of any comic server.
- **Watches the filesystem** and auto-imports new or changed comics.
- **Custom covers** for Folders, Publishers, Imprints, Series, and Reading
  Lists.

### 🔎 Browse & Search

- Browse a tree of **Publishers, Imprints, Series, Volumes**, your **folder
  hierarchy**, or **Reading Lists**: the story arcs in your comics' tags, and
  lists you import or make.
- **Import reading lists** from ComicRack CBL files, URLs, the DieselTech
  catalog, Metron and Comic Vine, combine lists of one event, and make your own.
  A list shows its missing issues in place and continues where you left off.
- **Full-text search** across comic metadata.
- **Filter and sort** on any metadata field, including per-user unread status.
- A **multi-sortable metadata table** view for power browsing.
- **Save and load** named views and searches.
- **Your own reading lists**, such as "Want to Read", holding issues and whole
  Publishers, Imprints, Series, Volumes, Folders or other lists that stay
  current — filterable per user.

### 🏷️ Edit & Tag

- **Edit tags** on one or many comics right in the browser — credits, story
  arcs, identifiers, and more — written back to your comic files. Requires the
  comics directory mounted **writable** with filesystem write permission.
- **Online tagging** looks up and applies metadata from online sources, with
  interactive match prompts and per-source credentials in the Admin Tagging tab.
- **Rename comic files** to the comicbox naming scheme derived from their tags,
  with a filename preview and confirmation, when editing tags or tagging online.

### 📖 Read

- Adapts to any screen with multiple **aspect ratios and reading directions**.
- **Per-user reading progress and settings**, preserved even without an account.
- **Page bookmarks** for logged-in users, named or not, shown on the page slider
  and reached from the bookmark menu or the keyboard.

### 👥 Users & Access

- **Anonymous browsing** or registration-required mode — your choice.
- **Private libraries** restricted to specific groups of users.
- Optional **age restrictions** for age-tagged comics.
- Optional **self-service password reset** by email (requires SMTP config).

### 🔌 Integrations

- **OPDS 1 & 2** syndication with streaming, search, and authentication.
- **KOReader progress sync** (experimental) through KOReader's built in Progress
  sync plugin.
- **OIDC single sign-on** with identity providers like Authentik and Authelia.
- **Remote-User HTTP header SSO** for reverse-proxy single sign-on (tinyauth,
  Authelia, Authentik proxy mode).
- **Fail2Ban** log for IP-banning failed login attempts.

### 🪶 Operations

- Runs in **1 GB of RAM** (faster with more).
- **GPLv3** licensed.

### Examples

- _Filter by_ a Reading List and Unread, _Order by_ Reading Order to read an
  event in order.
- _Filter by_ Unread and _Order by_ Added Time to see your latest unread comics.
- _Search by_ your favorite character to find their appearances across different
  comics.

## 👀 Demonstration

You may browse a [live demo server](https://demo.codex-reader.app/) to get a
feel for Codex.

## 📜 News

Codex has a [NEWS file](NEWS.md) to summarize changes that affect users.

## 🕸️ HTML Docs

[HTML formatted docs are available here](https://codex-comic-reader.readthedocs.io)

## 📦 Installation

### Install & Run with Docker

Run the official
[Docker Image](https://github.com/ajslater/codex/pkgs/container/codex) at
ghcr.io/ajslater/codex.

Read the
[Docker instructions](https://codex-comic-reader.readthedocs.io/DOCKER/)

You'll then want to read the [Administration](#administration) section of this
document.

### Install & Run on HomeAssistant server

If you have a [HomeAssistant](https://www.home-assistant.io/) server, Codex can
be installed with the following steps :

- Add the `https://github.com/alexbelgium/hassio-addons` repository by
  [clicking here](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Falexbelgium%2Fhassio-addons)
- Install the addon :
  [click here to automatically open the addon store, then install the addon](https://my.home-assistant.io/redirect/supervisor)
- Customize addon options, then then start the add-on.

### Install & Run as a Native Application

You can also run Codex as a natively installed python application with pip.
Codex requires Python 3.12 or later.

#### Binary Dependencies

You'll need to install the appropriate system dependencies for your platform
before installing Codex.

##### Linux Dependencies

###### Debian Dependencies

...and Ubuntu, Mint, MX, Window Subsystem for Linux, and others.

```sh
apt install build-essential libimagequant0 libjpeg-turbo8 libopenjp2-7 libssl3 libyaml-0-2 libtiff6 libwebp7 python3-dev python3-pip sqlite3 unrar zlib1g
```

Versions of packages like libjpeg, libssl, libtiff may differ between flavors
and versions of your distribution. If the package versions listed in the example
above are not available, try searching for ones that are with `apt-cache` or
`aptitude`.

```sh
apt-cache search libjpeg-turbo
```

###### Alpine Dependencies

```sh
apk add bsd-compat-headers build-base jpeg-dev libffi-dev libwebp openssl-dev sqlite yaml-dev zlib-dev
```

##### Install unrar Runtime Dependency on non-debian Linux

Codex requires [RARLAB's unrar](https://www.rarlab.com) to read CBR comic
archives; the bsdtar and 7-Zip fallbacks cannot extract them. Unrar is often not
packaged for Linux, but here are some instructions:
[How to install unrar in Linux](https://www.unixtutorial.org/how-to-install-unrar-in-linux/)

Unrar as packaged for Alpine Linux v3.14 seems to work on Alpine v3.15+

##### macOS Dependencies

Using [Homebrew](https://brew.sh/):

```sh
brew install jpeg libffi libyaml libzip openssl python sqlite unrar webp
```

#### Windows Installation

Windows users are encouraged to use Docker to run Codex, but it will also run
natively on the Windows Subsystem for Linux.

Installation instructions are in the
[Native Windows Dependencies Installation Document](https://codex-comic-reader.readthedocs.io/WINDOWS/).

#### Run Codex Natively

Once you have installed codex, the codex binary should be on your path. To start
codex, run:

```sh
codex
```

### Use Codex

Once installed and running you may navigate to <http://localhost:9810/>

### Supported Browsers

The oldest browsers Codex supports, and what each version covers:

| Browser                                  | Oldest version | Covers                                                             |
| ---------------------------------------- | -------------- | ------------------------------------------------------------------ |
| Safari on iPhone and iPad                | iOS 16.6       | iPhone 8, 8 Plus and X, iPad (5th generation), the first iPad Pros |
| Safari on Mac                            | Safari 16.6    | macOS 11                                                           |
| Chrome, Edge and other Chromium browsers | Chrome 138     | Android 8, macOS 11                                                |
| Firefox                                  | Firefox 140    | Firefox ESR 140                                                    |

Every browser on an iPhone or iPad uses Safari's engine, so the iOS version is
what counts there. On Safari older than 17.4, PDF pages with text display as
images.

### Install Codex as an App

Codex can live on your home screen and open in its own window, without the
browser's address bar.

- **iPhone and iPad:** open Codex in Safari, tap Share, then _Add to Home
  Screen_. This works from any address, with or without HTTPS.
- **Android:** open Codex in Chrome and choose _Install app_ from the menu. This
  needs HTTPS. Over plain HTTP, Chrome only adds a shortcut that opens in the
  browser.
- **Desktop:** Chrome and Edge show an install button in the address bar. This
  needs HTTPS too, except at `http://localhost`.

The page that says Codex is offline, and retries until the server is back, also
needs HTTPS, on every device.

Codex does not serve HTTPS itself. Two ways to add it:

- A [reverse proxy](#reverse-proxy) with a certificate. If logging in then fails
  with a 403 error, see [CSRF 403 behind a proxy](#csrf-403-behind-a-proxy).
- [Tailscale Serve](https://tailscale.com/kb/1312/serve), for devices on your
  own tailnet: `tailscale serve --bg 9810` gives Codex an HTTPS address with a
  certificate.

<a name="administration"></a>

## 👑 Administration

### Navigate to the Admin Panel

- Click the hamburger menu ☰ to open the browser settings drawer.
- Log in as the 'admin' user. The default administrator password is also
  'admin'.
- Navigate to the Admin Panel by clicking on its link in the browser settings
  drawer after you have logged in.

### Change the Admin password

The first thing you should do is log in as the admin user and change the admin
password.

- Navigate to the Admin Panel as described above.
- Select the Users tab.
- Change the admin user's password using the small lock button.
- You may also change the admin user's name with the edit button.
- You may create other users and grant them admin privileges by making them
  staff.

### Add Comic Libraries

The second thing you will want to do is log in as an Administrator and add one
or more comic libraries.

- Navigate to the Admin Panel as described above.
- Select the Libraries tab in the Admin Panel
- Add a Library with the "+ LIBRARY" button in the upper left.

### Reset the admin password

If you forget all your superuser passwords, you may restore the original default
admin account by running codex with the `CODEX_RESET_ADMIN` environment variable
set.

```sh
CODEX_RESET_ADMIN=1 codex
```

or, if using Docker:

```sh
docker run -e CODEX_RESET_ADMIN=1 -v host-parent-dir/config:/config ghcr.io/ajslater/codex
```

### 🎚️ Default Settings for New Sessions

The Admin Panel's Defaults tab sets the browser and reader settings new sessions
start with: the top collection and which collections to show, the sort order,
cover or table view and the table columns for each collection, the time and
filename display, the read state filter, and the reader's fit, reading
direction, two pages, page turn animation and caching. It replaces the old
Default View setting.

- Defaults apply to new sessions and to browser and reader resets. A new user
  keeps the settings their anonymous session started with.
- Visitors who already have settings keep them. To move existing anonymous
  sessions that still hold the old default, tick "Also apply to existing
  anonymous sessions" before you save. Settings a visitor changed are kept.
- A collection's default table columns apply to every visitor who hasn't picked
  their own columns for that collection.
- Folders can only be the default top collection while Folder View is on.
- OPDS keeps the factory defaults, except its top collection.

<a name="backup-restore-user-data"></a>

### 💾 Backup & Restore User Data

Codex's main SQLite database (`codex.sqlite3`) holds two very different kinds of
data: comic metadata, which can always be rebuilt by re-scanning your library,
and _user_ data — accounts, reading progress, reading lists, browser settings,
library definitions, admin flags — which cannot. To make the second kind survive
a database loss or rebuild, Codex snapshots every user-bound row into dated,
compressed backups: the **user data sidecar**.

#### Where it lives

```text
<CODEX_CONFIG_DIR>/backups/user_data.<date>.sql.xz
```

— xz-compressed SQL dumps beside the database backups. The newest 7 are kept. A
`user_data.sqlite` left in the config directory by an older Codex can still be
restored until the next snapshot removes it.

#### What it contains

Users (with hashed passwords), API keys (hashed too, so a restored key still
logs in, though a key revoked since the snapshot stays revoked), groups &
permissions, group memberships, libraries and their access lists, reading
progress, page bookmarks, reading lists you imported or made, per-user browser
and reader settings, admin flags, timestamps, online-tagging defaults, and the
default settings for new sessions.

It deliberately does **not** mirror anything derivable from a filesystem
re-scan: comics, publishers, series, volumes, folders, story arcs, tags,
credits, the full-text search index. Those rebuild themselves when the librarian
re-imports your library.

#### Taking a snapshot

The sidecar is **not** continuously updated. A snapshot is taken:

- automatically every night, as part of the existing Janitor sweep (right after
  the database backup); and
- on demand, whenever you click **Snapshot Now** on the Admin Panel's
  **Restore** tab, or run `Snapshot User Data Sidecar` from the Jobs tab.

Each snapshot is a complete point-in-time copy of the user data, never a partial
log. A second snapshot on the same day replaces that day's file.

#### Backing it up offsite

Copy the newest `user_data.<date>.sql.xz` somewhere safe. Each file is
self-contained: nothing else is needed to restore from it. For the latest data,
take a fresh snapshot first (Restore tab → Snapshot Now) and copy that file.

#### Restoring

Two equivalent paths:

**From the Admin Panel:** open the **Restore** tab, pick a backup and click
_Restore Now_. A dry-run option reports what _would_ happen without writing.

**From the command line:**

```sh
codex restore_user_data            # the newest backup in CODEX_CONFIG_DIR/backups
codex restore_user_data --dry-run  # report only
codex restore_user_data --from /path/to/user_data.2026-12-20.sql.xz
```

Both paths are idempotent: re-running a restore on top of an already-restored
database is safe. Rows whose targets can't be resolved (a deleted comic, a
renamed tag) are logged to `restore_user_data.log` in your config directory and
skipped — the operation never aborts.

#### Migrating to a new host

1. On the old host, take a fresh snapshot (Restore tab → Snapshot Now).
2. Stop the old Codex.
3. Copy the snapshot's `user_data.<date>.sql.xz` to the new host.
4. Start Codex on the new host with your comics mounted at the same library
   paths.
5. Let the librarian finish its initial filesystem scan, then run
   `codex restore_user_data --from <that file>`, or put it in the new host's
   `backups` folder, pick it on the Restore tab and click _Restore Now_.

Reading progress and page bookmarks reattach by comic path, reading list items
by name-chain (e.g. publisher → imprint → series), and tag filters by tag name.
As long as your library paths and tag names match, everything reattaches.

#### Moving a library's folder

A library's folder can't be changed once the library exists. If the comics move:

- **Docker:** change the host side of the volume and keep the container path,
  such as `/comics`. Codex sees no change.
- **Otherwise:** leave a symbolic link at the old path pointing to the new
  folder. On Linux, filesystem events and polling both follow the link. On macOS
  only polling does, so leave _Poll Filesystem Periodically_ on for that
  library.

Don't delete the library and add it again. Deleting a library erases its reading
progress and page bookmarks for every user, and a user data backup can't restore
them at the new folder, because they reattach by comic path.

### Private Libraries

In the Admin Panel you may configure private libraries that are only accessible
to specific groups.

A library with _no_ groups is accessible to every user including anonymous
users.

A library with _any_ groups is accessible only to users who are in those groups.

Use the Groups admin panel to create groups and the Users admin panel to add and
remove users to groups.

#### Include and Exclude Groups

Codex can make groups for libraries that exclude groups of users or exclude
everyone and include only certain groups of users.

### PDF Metadata

Codex reads PDF metadata from the filename, PDF metadata fields and also many
formats of common complex comic metadata if they are embedded in the PDF
`keywords` field.

If you decide to include PDFs in your comic library, I recommend taking time to
rename your files so Codex can find some metadata. Codex recognizes several file
naming schemes. This one has good results:

`{series} v{volume} #{issue} {title} ({year}) {ignored}.pdf`

Complex comic metadata, such as ComicInfo.xml, can be also be embedded in the
keywords field by using the [comicbox](https://github.com/ajslater/comicbox)
command line tool. Codex will read this data because it relies on comicbox
internally. Not many people use comicbox or embedded metadata in PDFs in this
fashion, so you likely won't find it unless you've added it yourself.

### 🗝️ API with Key Access

Every API credential is an **API key**, made in the **API Access** dialog: the
**OPDS & APIs** button at the bottom of the side drawer, or **Profile → API
Access**. The dialog also lists the URL of each API you may use. Codex shows a
key once, when you make it, and stores only a hash of it. Each kind of key logs
in to some APIs only:

| Key             | Logs in to                                               |
| --------------- | -------------------------------------------------------- |
| Device Key      | OPDS and KOReader sync                                   |
| Stats key       | The admin Stats API, `/api/v4/admin/stats` (admins only) |
| Universal Token | Everything, `/api/v4/` included (legacy, see below)      |

**Stats keys.** Each admin makes their own. Send one as `?apiKey=<key>` or as
`Authorization: Bearer <key>`. A Stats key logs in as the admin who made it and
stops working if that user stops being an admin. Upgrading from an older version
revokes the old server-wide API key: make a Stats key to replace it.

**Universal Tokens.** Before v2.7.0 every user had one Authorization Bearer
Token that logged in everywhere. Upgrading keeps each existing token as a key
named "Universal Token", which works until you revoke it. It can no longer be
shown or made again: replace it with Device Keys.

**Turning APIs off.** The **APIs** group in **Admin → Settings** turns OPDS,
KOReader Sync and Stats API keys on and off. An API that is off disappears from
the API Access dialog, and the Stats tab keeps working with Stats API keys off.

### 📧 Email & Password Reset

By default Codex has no outbound email and the "Forgot password?" link is
hidden. To enable self-service password reset, configure SMTP in the Admin
Panel's **Email** tab — editable without a restart. You must set at least a host
and either a from-address or user; until then the feature stays off and the
reset endpoints return 404.

The `[email]` section in `codex.toml` (and the `CODEX_EMAIL_*` environment
variables) is **deprecated**: those values are imported once on upgrade and
otherwise only seed the initial Admin settings. See the
[Full `codex.toml` Reference](#full-codextoml-reference) below.

Provider-specific notes:

- **Gmail**: requires a 16-character App Password (regular passwords are
  rejected by Google's SMTP). Account → Security → App Passwords. Use
  `port = 587`, `use_tls = true`, and set `from_address` to the same address as
  `user`.
- **Amazon SES**: `from_address` MUST be a verified SES identity (the domain or
  address). Use the SMTP credentials from the SES console, not IAM keys
  directly.
- **Mailgun / SendGrid / generic SMTP relays**: usually accept `user` as the
  authenticated sender; `from_address` defaults to that when blank.

If `register_verification` is enabled (Admin → Auth → "Verify New User Email"),
new sign-ups receive an activation email and stay inactive until they click the
link. Has no effect until email (SMTP) is configured.

Existing users created before this feature won't have an email on file and can't
request a reset; admins can backfill addresses on the Users admin tab, or users
can set their own via Profile (the user menu).

## 🎛️ Configuration

### Config Dir

The default config directory is `config/` directly under the working directory
you run codex from. You may specify an alternate config directory with the
environment variable `CODEX_CONFIG_DIR`.

The config directory contains a file named `codex.toml` where you can specify
ports and bind addresses. If no `codex.toml` is present Codex copies a default
one to that directory on startup. e.g.

```toml
[server]
host = "0.0.0.0"
port = 9810
url_path_prefix = ""
```

The config directory also holds the main sqlite database, the `user_data.sqlite`
sidecar (see [Backup & Restore User Data](#backup-restore-user-data)), a Django
cache, and comic book cover thumbnails.

### Full `codex.toml` Reference

All available options with their defaults. Uncomment to override. Codex writes
this file to the config directory on first startup if one is not already
present.

> [!WARNING]
>
> **Deprecated since v2.0.0:** the `[browser]`, `[throttle]`, and `[email]`
> sections (and their matching `CODEX_*` environment variables) are now managed
> in the Admin Panel — browser page size and rate limits on the **Settings**
> tab, SMTP on the **Email** tab — and are editable without a restart. Values
> here are imported once on upgrade and otherwise only seed the initial Admin
> settings. The `[server]`, `[logging]`, `[cache]`, and `[auth]` sections are
> still configured here.

```toml
# Codex Configuration File
# Copy to config/codex.toml and edit as needed.
# Environment variables override values in this file.
# See README.md for full documentation.

# [server]
# Granian ASGI server settings
# host = "0.0.0.0"
# port = 9810
# Number of worker processes. 1 is recommended for containerized environments.
# workers = 1
# HTTP version: "auto", "1", or "2"
# http = "auto"
# Enable websockets (required for Codex live updates)
# websockets = true
# HTTP path prefix for codex (e.g. "/codex" for reverse proxy sub-path)
# url_path_prefix = ""
# Public origins accepted for CSRF when a reverse proxy serves Codex under
# another scheme or host than Codex sees (e.g. https in front of http).
# First make sure the proxy sends X-Forwarded-Proto and X-Forwarded-Host.
# A correctly configured proxy does, and then you shouldn't need this.
# csrf_trusted_origins = ["https://comics.example.com"]

# [logging]
# Log level: TRACE, DEBUG, INFO, SUCCESS, WARNING, ERROR, CRITICAL
# loglevel = "INFO"
# log_retention = "6 months"
# log_to_console = true
# log_to_file = true
# Directory for log files. Defaults to <config_dir>/logs.
# log_dir = ""

# [cache]
# Directory for the file-based cache (covers, query results, etc).
# Defaults to <config_dir>/cache.
# dir = ""

# [browser]
# Deprecated: now set on the Admin Settings tab (seeds the initial default).
# max_obj_per_page = 100

# [throttle]
# Deprecated: now set on the Admin Settings tab (seeds initial defaults).
# Rate limiting (requests per minute). 0 = disabled.
# anon = 0
# user = 0
# opds = 0
# opensearch = 0
# Password reset requests per hour, per IP. Defaults to 5.
# reset_password = 5

# [email]
# Deprecated: now set on the Admin Email tab (seeds initial defaults).
# SMTP configuration for outbound email. When unset, password-reset and
# email-verification features stay disabled and the related endpoints
# respond 404. Set `host` AND `from_address` (or `user`) to enable.
#
# IMPORTANT: codex.toml stores credentials in plain text. Restrict file
# permissions (chmod 600) and consider environment variable overrides
# (CODEX_EMAIL_PASSWORD) for secrets management systems.
#
# host = ""
# port = 587
# user = ""
# password = ""
# use_tls = true
# use_ssl = false
# timeout = 10
# Sender address. If blank, `user` is used as the From address. Many
# providers accept the auth user as sender; SES and similar require an
# explicit verified identity here.
# from_address = ""
# subject_prefix = "[Codex] "

# [auth]
# Allows authentication without authorization via the Remote-User header.
# Only enable if you have authorization in front of Codex. Dangerous.
# remote_user = false
# Log failed login attempts to a separate file. Useful as input for
# banning tools like fail2ban, CrowdSec, or sshguard.
# Line format: "<ISO timestamp> | Failed login from <ip> user=<username>"
# Example fail2ban failregex:
#   ^\s*\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| Failed login from <HOST> user=.*$
# failed_login_log = false
# Path to the failed-login log. Defaults to <log_dir>/failed_logins.log.
# failed_login_log_path = ""
# When behind a reverse proxy, trust X-Forwarded-For for the client IP.
# Disable if Codex is exposed directly (otherwise clients can forge their IP).
# failed_login_log_trust_forwarded_for = true
```

### Environment Variables

Environment variables override values set in the TOML config file.

#### General

- `TIMEZONE` or `TZ` will explicitly set the timezone in long format (e.g.
  `"America/Los Angeles"`). This is useful inside Docker because codex cannot
  automatically detect the host machine's timezone.
- `DEBUG_TRANSFORM` will show verbose information about how the comicbox library
  reads all archive metadata sources and transforms it into a the comicbox
  schema.
- `CODEX_CONFIG_DIR` will set the path to codex config directory. Defaults to
  `$CWD/config`

##### Server

- `GRANIAN_HOST` the IP or hostname to serve Codex from. Defaults to "0.0.0.0",
  all interfaces.
- `GRANIAN_PORT` the port to serve Codex from. Defaults to 9810.
- `GRANIAN_WORKERS` Number of worker processes. 1 recommended for containerized
  environments.
- `GRANIAN_HTTP` HTTP protocol to use. "auto", "1" or "2". Defaults to "auto".
  Generally you want to serve codex from behind nginx or traefik which will
  handle the protocol, even HTTP 3, so this should stay on "auto".
- `GRANIAN_WEBSOCKETS` Enable websockets. Required for codex live updates.
  Default true.
- `GRANIAN_URL_PATH_PREFIX` HTTP path prefix for codex (e.g. "/codex" for
  reverse proxy sub-path). Defaults to "".
- `CODEX_CSRF_TRUSTED_ORIGINS` Comma-separated public origins (e.g.
  `https://comics.example.com`) accepted for CSRF behind a reverse proxy. See
  [CSRF 403 behind a proxy](#csrf-403-behind-a-proxy). Defaults to none.

##### Repair

- `CODEX_RESET_ADMIN=1` will reset the admin user and its password to defaults
  when codex starts.
- `CODEX_FIX_FOREIGN_KEYS=1` will check for and try to repair illegal foreign
  keys on startup.
- `CODEX_INTEGRITY_CHECK=1` will perform database integrity check on startup.
- `CODEX_FTS_INTEGRITY_CHECK=1` will perform an integrity check on the full text
  search index.
- `CODEX_FTS_REBUILD=1` will rebuild the full text search index.

#### Logging

- `LOGLEVEL` will change how verbose codex's logging is. Valid values are
  `CRITICAL`, `ERROR`, `WARNING`, `SUCCESS`, `INFO`, `DEBUG`, and the overly
  noisy `TRACE`. The default is `INFO`.
- `CODEX_LOG_DIR` sets a custom directory for saving logfiles. Defaults to
  `$CODEX_CONFIG_DIR/logs`
- `CODEX_LOG_RETENTION` how long to keep logs. Defaults to "6 months".
- `CODEX_LOG_TO_FILE=0` will not log to files.
- `CODEX_LOG_TO_CONSOLE=0` will not log to the console.

#### Cache

- `CODEX_CACHE_DIR` sets a custom directory for the file-based cache (Django
  cache entries and comic book cover thumbnails). Defaults to
  `$CODEX_CONFIG_DIR/cache`. Useful for placing the cache on a separate (e.g.
  faster or ephemeral) volume from the rest of the config directory.

##### Browser

> [!WARNING]
>
> **Deprecated:** set Browser Page Size on the Admin **Settings** tab instead;
> this only seeds the initial default.

- `CODEX_BROWSER_MAX_OBJ_PER_PAGE` the maximum number of objects per page.
  Defaults to 100.

#### Throttling

> [!WARNING]
>
> **Deprecated:** set rate limits on the Admin **Settings** tab instead; these
> variables only seed the initial defaults.

Codex contains some experimental throttling controls. The value supplied to
these variables will be interpreted as the maximum number of allowed requests
per minute. For example, the following settings would limit each described group
to 2 queries per second.

- `CODEX_THROTTLE_ANON=30` Anonymous users
- `CODEX_THROTTLE_USER=30` Authenticated users
- `CODEX_THROTTLE_OPDS=30` The OPDS v1 & v2 APIs (Panels uses this for search)
- `CODEX_THROTTLE_OPENSEARCH=30` The OPDS v1 Opensearch API

#### Authentication

- `CODEX_AUTH_REMOTE_USER` will allow unauthenticated logins with the
  Remote-User HTTP header. This can be very insecure if not configured properly.
  Please read the Remote-User docs devoted to it below.
- `CODEX_AUTH_FAILED_LOGIN_LOG=1` will append every failed login attempt (form
  login and OPDS Basic auth) to a separate log file for consumption by banning
  tools like fail2ban, CrowdSec, or sshguard. Disabled by default. See the
  [Failed-Login Log](#failed-login-log) section below.
- `CODEX_AUTH_FAILED_LOGIN_LOG_PATH` overrides the failed-login log path.
  Defaults to `$CODEX_LOG_DIR/failed_logins.log`.
- `CODEX_AUTH_FAILED_LOGIN_LOG_TRUST_FORWARDED_FOR=0` makes the failed-login log
  use `REMOTE_ADDR` instead of the leftmost `X-Forwarded-For` entry. Default is
  `1` (trust XFF), which is correct when Codex sits behind a reverse proxy. Set
  to `0` when Codex is exposed directly so that clients can't forge
  `X-Forwarded-For` to poison the log.
- OIDC single sign-on has no environment variables or TOML keys — it is
  configured in the Admin UI under the **Auth** tab. See the
  [OIDC Single Sign On](#oauth-oidc) section below.

### Reverse Proxy

[nginx](https://nginx.org/) is often used as a TLS terminator and subpath proxy.

Here's an example nginx config with a subpath named '/codex'.

```nginx
# Only send "Connection: upgrade" for real WebSocket requests; plain HTTP
# requests get "Connection: close". This map must live in the http {} block.
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

# Use "^~" so this prefix wins over any regex location (e.g. a shared
# "location ~* \.(js|css|...)$" or "/static" block common in multi-app /
# Organizr / SWAG setups). Without "^~", such a regex hijacks requests like
# /codex/static/assets/*.js and returns 404 even though Codex serves them
# correctly, giving a blank page with a working favicon. See GitHub #784.
location ^~ /codex {
    proxy_pass         http://codex:9810;
    # HTTP
    proxy_set_header   Host $http_host;
    proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header   X-Forwarded-Host $server_name;
    proxy_set_header   X-Forwarded-Port $server_port;
    proxy_set_header   X-Forwarded-Proto $scheme;
    proxy_set_header   X-Real-IP $remote_addr;
    proxy_set_header   X-Scheme $scheme;
    # Websockets (Codex live updates)
    proxy_http_version 1.1;
    proxy_set_header   Upgrade $http_upgrade;
    proxy_set_header   Connection $connection_upgrade;
    # Codex reads http basic authentication.
    # If the nginx credentials are different than codex credentials use this line to
    #   not forward the authorization.
    proxy_set_header   Authorization "";
    # Let clients see "Server: codex/<version>" instead of "Server: nginx".
    # nginx hides the upstream Server header by default. See below.
    proxy_pass_header  Server;
}
```

Specify a reverse proxy sub path (if you have one) in `config/codex.toml`

```toml
[server]
url_path_prefix = "/codex"
```

If you put an authenticating reverse proxy (Organizr, Authelia, etc.) in front
of the `/codex` location with `auth_request`, exempt the API the way Codex's own
examples do (`location /codex/api { auth_request off; ... }`); the `^~` note
above is what keeps the static assets reachable. Exempt `/codex/koreader/` the
same way: KOReader cannot pass an auth proxy and logs in with a Device Key.

#### CSRF 403 behind a proxy

> [!NOTE]
>
> In general, a correctly configured reverse proxy shouldn't need
> `csrf_trusted_origins` or `CODEX_CSRF_TRUSTED_ORIGINS` at all.

If logging in or saving changes fails with a 403 "CSRF Failed" error behind a
reverse proxy, first make sure the proxy sends `X-Forwarded-Proto` and
`X-Forwarded-Host` (the nginx example above does). Codex compares them with the
browser's `Origin` header. Only if the proxy can't send them, or the error
persists, add the public origin the browser uses to `config/codex.toml`:

```toml
[server]
csrf_trusted_origins = ["https://comics.example.com"]
```

or set `CODEX_CSRF_TRUSTED_ORIGINS="https://comics.example.com"` (comma
separated for more than one). An origin is `scheme://host[:port]` with no path;
`https://*.example.com` trusts every subdomain.

Do not remove Django's `CsrfViewMiddleware` to work around the error. The API
enforces CSRF through Django REST Framework anyway, so removing it doesn't fix
the API, and it strips CSRF protection from Codex's other pages.

#### Preserving the Codex Server Header

Codex identifies itself with a `Server: codex/<version>` response header, which
is how OPDS clients, uptime monitors and support requests tell a Codex install
apart from whatever is proxying it. nginx does **not** pass that header through:
by default it hides `Date`, `Server`, `X-Accel-...` and `X-Pad` from the
upstream response and substitutes its own `Server: nginx/<version>`. Add
[`proxy_pass_header`](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass_header)
to the Codex location (as in the example above) to un-hide it:

```nginx
proxy_pass_header Server;
```

```console
$ curl -sI https://example.com/codex/ | grep -i '^server'
server: codex/2.2.8
```

Notes:

- `server_tokens off;` is not a substitute. It only shortens nginx's own header
  to `Server: nginx`; the Codex header is still discarded.
- Like `proxy_set_header`, `proxy_pass_header` is inherited from the enclosing
  `http {}` / `server {}` block **only if no `proxy_pass_header` is defined in
  the location itself**. Keep it in the same block as the rest of the Codex
  proxy headers.
- Other reverse proxies have their own rules for the `Server` header; if
  `curl -sI` shows something other than `codex/<version>`, check your proxy's
  documentation for passing upstream response headers through.

#### Nginx Reverse Proxy 502 when container refreshes

Nginx requires a special trick to refresh dns when linked Docker containers
recreate. See this
[nginx with dynamix upstreams](https://tenzer.dk/nginx-with-dynamic-upstreams/)
article.

#### Single Sign On and Third Party Authentication

<a name="oauth-oidc"></a>

##### OAuth & OIDC

Codex is a native OIDC client. Point it at an identity provider like
[Authentik](https://goauthentik.io/) or [Authelia](https://www.authelia.com/)
and a "Login with …" button appears on the login dialog and the unauthorized
screen. (tinyauth is not an OIDC provider — tinyauth users should use the
[Remote-User](#remote-user-authentication) method below instead.)

Configure it in the Admin UI under the **Auth** tab — there are no TOML keys or
environment variables for OIDC. Set at minimum the **Provider Name** (the login
button label), the issuer **Server URL** (discovery is fetched from
`<server-url>/.well-known/openid-configuration`), and the **Client ID**, then
flip the enable switch; the client secret is stored encrypted at rest. A **Test
Connection** button fetches the provider's discovery document and reports the
endpoints it advertises before you commit to the config. Every change takes
effect on the next request — no restart. The tab also carries the user-mapping
knobs (username claim, auto-provisioning, email linking, group sync, admin
group) and RP-initiated logout, all documented inline.

Register this redirect URI with your identity provider (including your
`url_path_prefix` if you use one):

```text
https://your-host[/url_path_prefix]/sso/oidc/login/callback/
```

**Identity mapping.** Users are keyed on the stable OIDC `sub` claim. On first
login, Codex links the login to an existing local user with the same username
(and by email if **Link by Email** is on); otherwise it creates a new user when
**Create Users on First Login** is on. With **Sync Groups** on, the identity
provider's groups claim replaces the user's Codex groups on every login — only
existing Codex groups are matched, never created — so IdP groups can drive Codex
library access controls. **Admin Group** members are granted (and, when absent
from the claim, revoked) Codex admin rights.

⚠️ Username linking includes admin accounts: an identity-provider user named
`admin` links to Codex's built-in `admin` account. Only enable OIDC against an
identity provider whose username namespace you control, and change the default
admin password regardless. ⚠️

**Provider notes.**

- **Authentik:** create an OAuth2/OpenID provider + application. The default
  `openid profile email` scope works as-is; `groups` is included in the profile
  scope. RP-initiated logout works.
- **Authelia:** register Codex as a client in `identity_providers.oidc` with a
  hashed client secret. Keep **Fetch Userinfo** on (Authelia serves username and
  email claims only from the userinfo endpoint) and add `groups` to the scope
  for group sync. Authelia does not implement RP-initiated logout; leave it off.

**Good to know.**

- The client secret is entered in the Admin UI and stored encrypted at rest — it
  never appears in `codex.toml` or the API responses.
- Codex sessions live 60 days; disabling a user at the identity provider does
  not end their existing Codex session. Deactivate the user in Codex too, or
  lower `SESSION_COOKIE_AGE`-equivalent exposure by logging them out.
- OIDC-created users have no local password, so OPDS readers can't use HTTP
  Basic auth for them. Use a [Device Key](#device-keys) as the OPDS password, or
  set a local password.
- On first start after upgrading, Codex applies a few small new database tables
  for the OIDC account linkage and the settings singleton.
- OIDC login failures are recorded in the [Failed-Login Log](#failed-login-log)
  when it is enabled.

##### Remote-User Authentication

Remote-User authentication tells Codex to accept a username from the webserver
and assume that authentication has already been done. This is very insecure if
you haven't configured an authenticating reverse proxy in front of Codex. This
is the right method for forward-auth gateways like
[tinyauth](https://tinyauth.app/), and also works with Authelia's `auth_request`
mode and Authentik's proxy outpost.

Here's a complete nginx location for the tinyauth case, assuming the tinyauth
server itself is already configured and reachable at `tinyauth:3000`:

```nginx
# In the http {} block (shared with the WebSocket map above).
# The internal auth endpoint nginx consults for every request.
location = /tinyauth {
    internal;
    proxy_pass              http://tinyauth:3000/api/auth/nginx;
    proxy_set_header        Host $host;
    proxy_set_header        X-Original-URL $scheme://$http_host$request_uri;
    proxy_pass_request_body off;
    proxy_set_header        Content-Length "";
}

location ^~ /codex {
    auth_request     /tinyauth;
    # Pass the authenticated username to Codex, OVERRIDING anything the
    # client sent. Never pass the client's own Remote-User through.
    auth_request_set $remote_user $upstream_http_remote_user;
    proxy_set_header Remote-User $remote_user;
    proxy_pass       http://codex:9810;
    # ... the same proxy_set_header / WebSocket lines as the
    # Reverse Proxy example above ...
}
```

The equivalent Traefik middleware (`forwardAuth` with
`authResponseHeaders: [Remote-User]`) or Caddy directive (`forward_auth` with
`copy_headers Remote-User`) works the same way: the proxy authenticates, then
injects `Remote-User` toward Codex.

Then enable it in Codex with `CODEX_AUTH_REMOTE_USER=1` or:

```toml
[auth]
remote_user = true
```

⚠️ Only turn on the `CODEX_AUTH_REMOTE_USER` environment variable if your
webserver sets the `Remote-User` header itself every time for the Codex
location, overriding any malicious client that might set it themselves. ⚠️

Checklist for a forward-auth deployment:

- The auth gate covers the **whole** Codex location — including `/opds/` and the
  WebSocket path `/api/v4/ws` — not just the HTML pages. If you exempt OPDS for
  reader apps, those requests fall back to Codex's own Basic/token auth, which
  is fine. Exempt `/koreader/` if you use KOReader sync: KOReader cannot pass
  forward-auth, and Codex checks its Device Key itself.
- A request with a client-forged `Remote-User` header and no proxy auth must be
  rejected or have the header overwritten (test it with
  `curl -H "Remote-User: admin"`).
- Remote-User and OIDC can be enabled at the same time; they are independent
  paths to a normal Codex session.

##### HTTP Token Authentication (legacy)

Codex still reads `Authorization: Bearer <token>` headers that carry a
**Universal Token**: the per-user Authorization Bearer Token of versions before
v2.7.0, kept on upgrade. A proxy that already sends one keeps working until the
token is revoked in the API Access dialog. Codex no longer makes these tokens,
so new setups should use Remote-User or OIDC above.

```nginx
set              user_token 'existing-universal-token';
proxy_set_header Authorization "Bearer $user_token";
```

### Failed-Login Log

Codex can append every failed login attempt to a dedicated log file in a format
easy for IP-banning tools (fail2ban, CrowdSec, sshguard, etc.) to parse. The
feature is off by default. Enable it by setting `CODEX_AUTH_FAILED_LOGIN_LOG=1`
or in `codex.toml`:

```toml
[auth]
failed_login_log = true
# failed_login_log_path = ""                       # defaults to <log_dir>/failed_logins.log
# failed_login_log_trust_forwarded_for = true      # set false if exposed directly
```

A single signal receiver covers both the form login at `/api/v4/auth/login` and
OPDS HTTP Basic auth — no separate setup per endpoint. The IP-bearing line is
written **only** to `failed_logins.log`; the main `codex.log` still records
Django's standard `"Unauthorized: /api/v4/auth/login"` (or `"Forbidden: ..."`)
WARNING for the same request, so the failure is visible in the main log without
the client IP. This keeps PII (IP + username) concentrated in one file that you
can chmod, forward to a SIEM, or retain on its own schedule.

Each line looks like:

```log
2026-05-10 12:34:56 | Failed login from 192.168.1.42 user=alice
```

#### X-Forwarded-For trust

The client IP is taken from the leftmost `X-Forwarded-For` entry when
`failed_login_log_trust_forwarded_for = true` (the default), falling back to
`REMOTE_ADDR`. This is correct when Codex sits behind a reverse proxy that sets
the header (the typical Docker deployment).

If Codex is exposed directly on its port, set
`failed_login_log_trust_forwarded_for = false` — otherwise a client can set
their own `X-Forwarded-For: 8.8.8.8` and your banning tool will ban that address
instead of the real attacker.

#### Example fail2ban filter

`/etc/fail2ban/filter.d/codex.conf`:

```ini
[Definition]
failregex = ^\s*\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \| Failed login from <HOST> user=.*$
ignoreregex =
```

`/etc/fail2ban/jail.d/codex.conf`:

```ini
[codex]
enabled  = true
filter   = codex
logpath  = /path/to/codex/config/logs/failed_logins.log
maxretry = 5
findtime = 10m
bantime  = 1h
```

Validate the filter against a real log with `fail2ban-regex` before enabling the
jail:

```sh
fail2ban-regex /path/to/codex/config/logs/failed_logins.log /etc/fail2ban/filter.d/codex.conf
```

### Restricted Memory Environments

Codex can run with as little as 1GB available RAM. Large batch jobs –like
importing and indexing tens of thousands of comics at once– will run faster the
more memory is available to Codex. The biggest gains in speed happen when you
increase memory up to about 6GB. Codex batch jobs do get faster the more memory
it has above 6GB, but with diminishing returns.

If you must run Codex in an admin restricted memory environment you might want
to temporarily give Codex a lot of memory to run a very large import job and
then restrict it for normal operation.

## 📖 Use

### 👤 Sessions & Accounts

Once your administrator has added some comic libraries, you may browse and read
comics. Codex will remember your preferences and reading progress in the browser
session. A new session starts with the default settings your administrator
chose. Codex destroys anonymous sessions and their reading progress after 60
days. To preserve these settings across browsers and after sessions expire, you
may register an account with a username and password. You will have to contact
your administrator to reset your password if you forget it.

### ᯤ OPDS

Codex supports OPDS syndication and OPDS streaming. The OPDS URLs are in the
**API Access** dialog: the **OPDS & APIs** button at the bottom of the side
drawer. They take the form:

`http(s)://host.tld(:9810)(/path_prefix)/opds/v1.2/`

or

`http(s)://host.tld(:9810)(/path_prefix)/opds/v2.0/`

An admin can turn OPDS off with **Admin → Settings → APIs → OPDS**. Every OPDS
URL then returns 404.

A signed-in user can put saved views on their OPDS start pages. In the side
drawer's **Load Saved View** menu, open a view's options (**⋮**) and tick **Show
on OPDS start page**. The view follows your reading lists on the start page, and
OPDS v2 clients also show a preview of its first five issues. A change can take
up to a minute to reach your reader apps.

#### OPDS v1 Clients

- iOS
    - [Panels](https://panels.app/)
    - [PocketBooks](https://pocketbook.ch/)
    - [KYBook 3](http://kybook-reader.com/)
    - [Chunky Comic Reader](https://apps.apple.com/us/app/chunky-comic-reader/id663567628)
    - [SpinRack](https://apps.apple.com/us/app/spinrack-comic-reader/id6831270255)
    - [Yomu](https://apps.apple.com/app/yomu/id6760745234)
    - [TapTap](https://apps.apple.com/app/id6816148181)
- Android
    - [Moon+](https://play.google.com/store/apps/details?id=com.flyersoft.moonreader)
    - [OPDS Reader](https://play.google.com/store/apps/details?id=ru.grimsel.opdsreader.play)
    - [Librera](https://play.google.com/store/apps/details?id=com.foobnix.pdf.reader)
    - [TapTap](https://play.google.com/store/apps/details?id=kr.nion.taptap)

Kybook 3 does not seem to support http basic authentication, so Codex users are
not supported.

#### OPDS v2 Clients

- iOS & macOS
    - [Stump](https://www.stumpapp.dev/guides/mobile/app) - Technically an
      Alpha, but stable and featureful.

- Multi Platform Mobile & Desktop
    - [Readest](https://readest.com/)

- Desktop
    - [ComicCatcher](https://github.com/comiccatcher/comiccatcher)

#### OPDS Authentication

##### Device Keys

Give each reader app its own **Device Key**, made in the **API Access** dialog.
A device key is a password for one app or device: use it in place of your
account password with HTTP Basic, or as a Bearer token. Each key has a name you
choose, such as "Panels on iPad", shows when it was last used, and can be
revoked on its own without logging out your other devices. The key is shown
once, when you make it; Codex stores only a hash of it.

Device keys work on OPDS and KOReader sync only. They do not log in to the web
UI or the `/api/v4/` API, so a key stored in a reader app cannot change your
account or, for admins, reach the admin API. Device keys are the way to use a
Basic-only OPDS reader when you log in with Single Sign On and have no Codex
password.

##### OPDS Login

The few clients that implement the OPDS 1.0 Authentication spec present the user
with a login screen for interactive authentication.

##### HTTP Basic

Some OPDS clients allow configuring HTTP Basic authentication in their OPDS
server settings. If the don't, you will have to add your username and password
to the URL. In that case the OPDS url will look like:

`http(s)://username:password@codex-server.tld(:9810)(/path_prefix)/opds/v1.2/`

The password may be a device key (recommended), a Universal Token, or your
account password.

##### HTTP Token

Some clients allow adding a unique login token to the HTTP headers. Codex will
read "Bearer" prefixed authorization tokens: `Authorization: Bearer <token>`.
The token may be a device key or a Universal Token. A Universal Token logs in
everywhere, so prefer a device key per reader app.

#### Reading Positions

OPDS v2 clients sync reading positions with
`GET`/`PUT /opds/v2.0/comics/<id>/position`, an
[OPDS Progression 1.0](https://drafts.opds.io/opds-progression-1.0.html)
document. Two Codex behaviors are worth knowing before you write a client
against it:

- **An empty `200` means "no position recorded yet", not an error.** The
  [OPDS Progression 1.0](https://drafts.opds.io/opds-progression-1.0.html) draft
  answers a book that has never been opened with `200 OK` and an empty payload,
  and Codex does the same. An empty body is distinct from a document with
  `progression: 0.0` (a book open on its first page), which is the distinction a
  Start vs. Continue button needs. Treat an empty `200` as "no position" and
  `404` as "no such book, or not yours." (Releases before v2.4.3 answered
  `204 No Content` here.) Errors other than `401` carry an
  [RFC 7807](https://www.rfc-editor.org/rfc/rfc7807) problem document; a
  successful `PUT` returns the stored Progression Document.
- **A position belongs to whoever asks for it.** Codex keys a reading position
  to the authenticated user, or, for anonymous use, to the session cookie. A
  client that browses feeds with HTTP Basic auth but fetches positions without
  it — or that discards cookies between requests — is asking as a different
  reader each time and will see an empty `200` where it expects its own
  position. Send the same credentials on position requests that you send on feed
  requests.
- **"Keep Reading" lists issues in progress.** The OPDS _Keep Reading_ group
  lists the issues you have started and not finished, most recently read first,
  so every entry there has a position. It is absent when nothing is in progress.
  The _Latest Unread_ and _Oldest Unread_ groups include issues you have never
  opened, and their position is the empty `200` above.

A comic whose file has temporarily vanished from disk is held for a retention
window rather than deleted outright. For that window it is hidden from every
feed and its position reads `404`, even for the reader who was in the middle of
it. Position writes are still accepted, so nothing a client syncs during the
outage is lost -- it becomes readable again when the file returns.

#### Supported OPDS Specifications

##### OPDS v1

- [OPDS 1.2](https://specs.opds.io/opds-1.2.html)
- [OPDS-PSE 1.2](https://github.com/anansi-project/opds-pse/blob/master/v1.2.md)
- [OPDS Authentication 1.0 (draft)](https://drafts.opds.io/authentication-for-opds-1.0.html)

##### OPDS v2

- [OPDS Catalog 2.0](https://specs.opds.io/opds-2.0.html)

- [OPDS 2.0 Digital Visual Narratives Profile (DiViNa)](https://github.com/readium/webpub-manifest/blob/master/profiles/divina.md)

- [OPDS Authentication 1.0 (draft)](https://drafts.opds.io/authentication-for-opds-1.0.html)

- [OPDS Progression 1.0 (draft)](https://drafts.opds.io/opds-progression-1.0.html)

- [OPDS 2.0 Authentication (proposal)](https://github.com/opds-community/drafts/discussions/43)

##### OpenSearch v1

- [OpenSearch 1.1 (draft)](https://github.com/dewitt/opensearch)

### 📲 KOReader Progress Sync

> [!NOTE]
>
> KOReader Sync is experimental. Expect rough edges, and please report problems
> on the issue tracker.

Codex can act as a [KOReader](https://koreader.rocks) progress sync (kosync)
server, so a comic read on a KOReader device and in the Codex web reader keeps
one reading position.

1. An admin turns on **Admin → Settings → APIs → KOReader Sync**. It is off by
   default, because while it is on Codex does extra work for KOReader alone.
   Codex then hashes the comics it already has so KOReader can recognize them.
   This reads a little of each file and shows as a job on the Jobs tab. Comics
   imported while it is on are hashed as they are imported.
2. Each user opens the **API Access** dialog in Codex (the **OPDS & APIs**
   button at the bottom of the side drawer), which shows the server URL, for
   example `https://codex.example.com/koreader`, including any reverse-proxy
   subpath.
3. In KOReader, open a book, then **Progress sync → Custom sync server** and
   enter that URL. Use **Register / Login** to log in with your Codex username
   and, as the password, a **Device Key** made for that device in API Access.
   Revoking the key logs out only that device. A Universal Token also works as
   the password. Your Codex login password does not work here. KOReader cannot
   register new users on Codex.
4. Choose **Document matching method**. **Binary** identifies a book by its
   contents and works for most libraries. If you write tags into your comics
   from Codex, the file changes and binary matching loses it. Choose
   **Filename** instead, which matches by file name. KOReader names an OPDS
   download `<author> - <title>` unless **Use server filenames** is on in its
   OPDS catalog settings, so turn that on for Filename matching. A file name
   that two of your comics share matches neither.

KOReader's own OPDS catalog browses Codex through the OPDS v1 URL, and shows the
saved views you put on the OPDS start page.

Limits:

- KOReader opens CBZ, CBR, CBT and PDF comics. It cannot open CB7.
- KOReader does not push or pull progress automatically unless you enable
  automatic sync in its Progress sync menu.
- The newest write wins. A device that was offline sends its queued position
  when it reconnects, and that can overwrite a newer one from the web reader.
- KOReader may count an archive's pages differently from Codex, for example when
  it skips image types it can't show. Codex then maps the position by
  percentage, which can land a page or two off.

## 🩺 Troubleshooting

### 📒 Logs

Codex collects its logs in the `config/logs` directory. Take a look to see what
th e server is doing.

You can change how much codex logs by setting the `LOGLEVEL` environment
variable. By default this level is `INFO`. To see more verbose messages, run
codex like:

```sh
LOGLEVEL=DEBUG codex
```

### 🩺 Doctor

The Admin panel's Doctor tab reports whether this install can read each comic
archive format, has the image codecs cover matching needs, whether comicbox's
config and package versions are in order, and whether the database, config
directory, library folders, filesystem watcher and stored credentials are
usable, with a fix for each problem. Codex logs the problems when it starts,
too.

The same report runs from the command line, which helps when Codex will not
start. In Codex's Python environment:

```sh
comicbox doctor
```

In Docker:

```sh
docker exec codex comicbox doctor
```

### Watching Filesystem Events with Docker

Codex tries to watch for filesystem events to instantly update your comic
libraries when they change on disk. But these native filesystem events are not
translated between macOS & Windows Docker hosts and the Docker Linux container.
If you find that your installation is not updating to filesystem changes
instantly, you might try enabling polling for the affected libraries and
decreasing the `poll_every` value in the Admin console to a frequency that suits
you.

### Emergency Database Repair

If the database becomes corrupt, Codex includes a facility to rebuild the
database. Place a file named `rebuild_db` in your Codex config directory like
so:

```sh
touch config/rebuild_db
```

Shut down and restart Codex.

The next time Codex starts it will back up the existing database and try to
rebuild it. The database lives in the config directory as the file
`config/codex.sqlite3`. If this procedure goes kablooey, you may recover the
original database at `config/backups/codex.sqlite3.before-rebuild.bak`. Codex
will remove the `rebuild_db` file.

### Warnings to Ignore

#### StreamingHttpResponse Iterator Warning

```pycon
packages/django/http/response.py:517: Warning: StreamingHttpResponse must consume synchronous iterators in order to serve them asynchronously. Use an asynchronous iterator instead.
```

This is a known warning and does not represent anything bad happening. It's an
artifact of the Django framework slowly supporting asynchronous server endpoints
and unfortunately isn't practical to remove yet.

## 📚Alternatives to Codex

- [Kavita](https://www.kavitareader.com/) has light metadata filtering/editing,
  supports comics, eBooks, and features for manga.
- [Komga](https://komga.org/) has light metadata editing and duplicate page
  elimination.
- [Ubooquity](https://vaemendis.net/ubooquity/) reads both comics and eBooks.

## 🔧 Popular comic utilities

- [Mylar](https://mylar.nerdfirehurricane.com/) is the best comic book manager
  which also has a built in reader.
- [Comicbox](https://comicbox.readthedocs.io/) is a powerful command line comic
  metadata editor, multi source online tagger, and multi metadata format
  synthesizer. It is what Codex uses under the hood to read comic metadata.
- [Metron Tagger](https://github.com/Metron-Project/metron-tagger) is a command
  line comic metadata editor. It will tag identified comics from online database
  sources.
- [Comictagger](https://github.com/comictagger/comictagger) is a comic metadata
  editor. It comes with a command line and desktop GUI. It will tag identified
  comics from online database sources.

## 🤝 Contributing

### 🐛 Bug Reports

Issues and feature requests are best filed on the
[Github issue tracker](https://github.com/ajslater/codex/issues).

## 💬 Support

I and other Codex users answer questions on the
[Codex Comic Server Discord](https://discord.gg/CU5kKxv7kg)

### 🛠 Develop

Codex's git repo is mirrored on [Github](https://github.com/ajslater/codex/)

Codex is a Django Python webserver with a VueJS front end.

`/codex/codex/` is the main django app which provides the webserver and
database.

`/codex/frontend/` is where the vuejs frontend lives.

Most of Codex development is now controlled through the Makefile. Type `make`
for a list of commands.

## 🔗 Links

- [Docker Image](https://github.com/ajslater/codex/pkgs/container/codex)
- [PyPi Package](https://pypi.org/project/codex/)
- [GitHub Project](https://github.com/ajslater/codex/)

## 🙏🏻 Thanks

- Thanks to [Aurélien Mazurie](https://pypi.org/user/ajmazurie/) for allowing me
  to use the PyPi name 'codex'.
- To [ProfessionalTart](https://github.com/professionaltart) for providing
  native Windows installation instructions.
- Thanks to the good people of [Mylar](https://mylar.nerdfirehurricane.com/)
  continuous feedback and comic ecosystem education.

## 😊 Enjoy

![These simple people have managed to tap into the spiritual forces that mystics and yogis spend literal lifetimes seeking. I feel... ...I feel...](docs/strange.jpg)
