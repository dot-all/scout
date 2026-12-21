# Deploying Scout for a team

Scout runs in three ways. Pick the one that fits who will use it.

| Mode | Who runs it | Sign-in | Data lives in |
|---|---|---|---|
| Desktop app | One person, on their own computer | Yes, their own account | The per-user folder of the system |
| Self-hosted | Your team, on a server you control | Yes | The data directory you choose |
| Hosted by us | Nobody on your side | Yes | Our servers |

This guide covers the self-hosted mode. The desktop app needs no deployment (see the README). In the hosted mode we operate the server and the steps below apply to us, not to you.

Everything referenced here is under [`deploy/`](../deploy): `Dockerfile`, `docker-compose.yml`, `Caddyfile`, `scout.service`, `backup.sh` and `demo-reset.sh`. They are examples: change the domain, the paths and the secrets before using them.

> The container image has not been built or run as part of writing this guide (Docker was not available on the machine used). The engine command, the first-run setup, the viewer account and the backup script were run directly against a local server; the Dockerfile, Compose file, Caddyfile and unit file were not started. Test them once on a throwaway server first.

## What `scout serve --team` does

```sh
scout serve --team --host 0.0.0.0 --port 8000 --db /data/scout.db
```

| Flag | Meaning |
|---|---|
| `--team` | Shared server: answer to any host name (without it only `localhost` and IP addresses are accepted, against DNS rebinding) and ask for the organization name at setup. Sign-in and roles (built-in owner, manager, analyst, viewer, plus the roles each organization defines) apply with or without it; older versions needed this flag for sign-in, so keep it in existing commands. |
| `--host` | Interface to listen on. Default `127.0.0.1`; use `0.0.0.0` inside a container and `127.0.0.1` when a proxy runs on the same machine. |
| `--port` | Default `8000`. |
| `--db` | Path of the main SQLite file. Default: `SCOUT_DB_PATH`, else `data/scout.db` relative to the working directory. |

Never expose the port to the internet without the reverse proxy: the engine speaks plain HTTP.

### Data directory layout

Everything lives next to the main database file (the "data directory"):

```
scout.db            main database: tenders, awards, users, organizations, sessions, and the data of organization 1
scout.db-wal, -shm  SQLite side files while the server runs
secrets.key         key of the encrypted secret store (file store, used when there is no system keychain)
secrets.enc         encrypted secrets: Mercado Público ticket, mail server settings, calendar link
documents/          uploaded files of organization 1
orgs/N/
  scout.db          follows, tracking, profile, activity, proposals of organization N (N >= 2)
  secrets.*         that organization's mail and calendar secrets
  documents/        that organization's uploaded files
```

Tenders, awards and the Mercado Público ticket are shared by all organizations; follows, tracking, documents, proposals and the profile are separate per organization. A server has no system keychain, so secrets go to the encrypted files; protect `secrets.key` like a password and keep it with the backup of `secrets.enc` (without the key the file is useless).

### First run

Open `https://your-domain/`. While no user exists, the page asks for the first owner's username, password (at least 10 characters, not a common password, not the username) and organization name. Setup works once, also when two people try at the same time; afterwards it answers 409. **Do this immediately after the first start**: whoever reaches the page first becomes the owner.

To skip the setup page (a provider provisioning instances), set `SCOUT_BOOTSTRAP_OWNER`, `SCOUT_BOOTSTRAP_PASSWORD` and optionally `SCOUT_BOOTSTRAP_ORGANIZATION` in the engine's environment for the first start. The engine creates that owner only while the database has no users, never prints the values, and the owner must choose a new password at first sign-in. Remove the variables afterwards. The Compose file passes them through from `.env`.

The owner then adds teammates in **Ajustes → Usuarios**, each with a role, and can define the organization's own roles in **Ajustes → Roles y permisos**. Each new account gets a one-time temporary password to hand over; the person chooses their own at first sign-in. A session ends after 24 hours without use or 7 days after sign-in; failed sign-ins are rate limited per account and per address. Sign-ins and access changes are listed in **Ajustes → Auditoría**. [access.md](access.md) describes roles, permissions, guard rails and sessions in detail.

If the only owner loses the password, run `docker compose exec engine scout reset-owner-password --username NAME` (systemd: `sudo -u scout /opt/scout/venv/bin/scout reset-owner-password --username NAME --db /var/lib/scout/scout.db`). It prints a one-time password and works only on the server's database file.

### The Mercado Público ticket

The ticket is one value for the whole server, shared by all organizations. The settings endpoints are not restricted to the local computer: they answer to signed-in owners and managers of any organization, so on a shared or hosted instance anyone with that role could replace the ticket. As the operator, set it in the environment, which takes precedence over a stored one, so a value pasted in the web has no effect:

- Docker: put `MERCADO_PUBLICO_TICKET=...` in the `.env` file next to `docker-compose.yml` (Compose reads it; keep it `chmod 600` and out of git).
- systemd: put it in `/etc/scout/scout.env`.

On a private instance for one company you can instead let the owner paste it in **Ajustes**.

A ticket in the environment takes precedence over a stored one. The refresh button in the app works for owners and managers, but a scheduled load keeps the data fresh without anyone clicking. Run the CLI from cron:

```sh
docker compose exec -T engine scout ingest --limit 200
docker compose exec -T engine scout ingest-quick-buys
```

(`scout ingest` and `ingest-quick-buys` use the same data directory as the server. Monthly open-data files can be loaded with `scout import-bulk` and need no ticket.)

Weekly digests and alerts need the `SMTP_*` variables (see the README); the examples pass them through.

## Option A: Docker Compose with Caddy

Caddy gets and renews a Let's Encrypt certificate by itself. You need a domain whose DNS `A`/`AAAA` record points to the server, and ports 80 and 443 open.

```sh
cd deploy
sed -i 's/scout.example.com/scout.yourcompany.cl/' Caddyfile
mkdir data && sudo chown 10001:10001 data       # the container runs as uid 10001
printf 'MERCADO_PUBLICO_TICKET=...\n' > .env && chmod 600 .env
docker compose up -d --build
docker compose logs -f
```

What the files do:

- `Dockerfile`: Python 3.12 slim, installs `apps/engine` with pip, runs as the non-root user `scout` (uid 10001), declares `/data` as a volume, and starts `scout serve --team --host 0.0.0.0`. It has a health check on `/health`. Build it from the repository root: `docker build -f deploy/Dockerfile -t scout-engine .`.
- `docker-compose.yml`: the engine (port 8000 only on the internal network, data in `./data`) and Caddy on 80/443. It sets `FORWARDED_ALLOW_IPS=*` so the engine sees the visitor's address from Caddy's `X-Forwarded-For` (needed for the per-address sign-in limit; safe because the engine port is not published).
- `Caddyfile`: automatic HTTPS, HSTS and other security headers, compression, and a 12 MB request body limit (the largest upload Scout accepts is a 10 MB document).

Secure cookies: the engine marks the session cookie `Secure` when the request arrives over HTTPS or carries `X-Forwarded-Proto: https`. Caddy sets that header, so sign-in works through it; any other proxy must send it too.

### Rate limiting

The engine already throttles failed sign-ins per account and per client address. For the rest, limit at the proxy. With systemd and Caddy on the same machine the address is right out of the box (uvicorn trusts `127.0.0.1`); with any other proxy set `FORWARDED_ALLOW_IPS` to the proxy's address. Caddy's rate limiting is not in the standard build: use a build with the `caddy-ratelimit` plugin (`xcaddy build --with github.com/mholt/caddy-ratelimit`), then add inside the site block, for example:

```
rate_limit {
	zone per_client {
		key    {remote_host}
		events 120
		window 1m
	}
}
```

Alternatively limit at the firewall or CDN in front of the server (for example 120 requests per minute per address, stricter on `POST /auth/login`). Whatever you choose, the 429 responses should be rare for real users and common for scrapers.

## Option B: systemd without Docker

```sh
sudo useradd --system --home-dir /var/lib/scout --create-home --shell /usr/sbin/nologin scout
sudo python3.12 -m venv /opt/scout/venv
sudo /opt/scout/venv/bin/pip install /path/to/scout/apps/engine
sudo install -d -m 700 -o root /etc/scout
echo 'MERCADO_PUBLICO_TICKET=...' | sudo tee /etc/scout/scout.env && sudo chmod 600 /etc/scout/scout.env
sudo cp deploy/scout.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now scout
```

The unit listens on `127.0.0.1:8000` only. Put any reverse proxy in front: install Caddy from your distribution and use the same `Caddyfile` with `reverse_proxy 127.0.0.1:8000`. Logs: `journalctl -u scout -f`.

## Security checklist

- [ ] HTTPS only. The engine is reachable solely through the proxy; ports 80/443 are the only ones open to the internet.
- [ ] You created the owner right after the first start (or bootstrapped it from the environment and removed the variables), with a long unique password (a passphrase of 4+ words; 10 characters is the technical minimum).
- [ ] Teammates have the lowest role they need: viewers read, analysts edit lists and propose bids, managers also decide bids and change settings, owners also manage people, roles and the audit log. Custom roles are reviewed in **Ajustes → Roles y permisos**.
- [ ] People who leave are deactivated or removed in **Ajustes → Usuarios**; **Auditoría** is checked now and then for failed sign-ins.
- [ ] The ticket and `SMTP_*` secrets live in a file readable only by root (or in a secrets manager), not in the repository or in shell history.
- [ ] `secrets.key` is backed up and kept private; the data directory is not world-readable.
- [ ] Backups run nightly, are copied off the machine, and you restored one at least once.
- [ ] You apply updates (see Upgrading) and operating-system security patches.
- [ ] A rate limit and a body size limit are active at the proxy.
- [ ] Sessions are server-side: if a laptop is lost, end that user's sessions in **Usuarios → Sesiones**, reset the password or deactivate the account.

## Backups and restore

Do not copy a live SQLite database with `cp`: recent writes sit in the `-wal` side file. `deploy/backup.sh` takes consistent snapshots with `sqlite3 .backup` of `scout.db` and every `orgs/N/scout.db`, and copies the secrets and documents:

```sh
deploy/backup.sh ./data /var/backups/scout       # prints the new folder
```

It needs the `sqlite3` command-line tool on the host (`apt install sqlite3`). Run it nightly from cron, then copy the folder somewhere else:

```
30 3 * * * /opt/scout/deploy/backup.sh /opt/scout/deploy/data /var/backups/scout
```

Remove old snapshots with `find /var/backups/scout -maxdepth 1 -mtime +14 -exec rm -rf {} +`.

**Restore:** stop the server, replace the data directory content with a snapshot (including `secrets.key`), fix ownership and start again.

```sh
docker compose stop engine
rm -rf data/* && cp -pR /var/backups/scout/scout-YYYYMMDD-HHMMSS/. data/
sudo chown -R 10001:10001 data
docker compose start engine
```

(With systemd: `systemctl stop scout`, copy into `/var/lib/scout`, `chown -R scout:scout /var/lib/scout`, `systemctl start scout`.)

## Upgrading

1. Take a backup.
2. Docker: `git pull && docker compose up -d --build`. systemd: `git pull && sudo /opt/scout/venv/bin/pip install --upgrade /path/to/scout/apps/engine && sudo systemctl restart scout`.
3. Check `https://your-domain/health` answers `{"status":"ok"}` and sign in.

Database schema changes are applied by the engine when it opens each file, so there is no separate migration step. To roll back, restore the backup and check out the previous version.

## Public demo instance

A demo that anyone can try, wiped every night:

1. Run a normal team instance on its own server and domain, with a **separate** ticket-less setup: do not give it your real ticket, since all visitors share the server.
2. Create the demo owner, load some tenders (`scout import-bulk` with a monthly file needs no ticket) and set up a plausible organization.
3. Create the public viewer in **Ajustes → Usuarios** with the *Solo lectura* role, sign in once as `viewer` with the temporary password and choose the public password (for example `demo-viewer-123`). The viewer role can read and cannot change anything. Publish that username and password on the landing page; they are not secret. Through the API, every write request needs the `x-scout-request: 1` header; `deploy/demo-reset.sh` shows the same steps with `curl`.
4. Stop the server and take the seed with `deploy/backup.sh`, keep it as `SEED_DIR`.
5. Schedule `deploy/demo-reset.sh` at night. It stops the service, restores the seed, restarts it and recreates the viewer if the seed lacks one (systemd setup):

   ```
   0 4 * * * SEED_DIR=/srv/seed DATA_DIR=/var/lib/scout OWNER_USER=owner OWNER_PASSWORD=... VIEWER_PASSWORD=demo-viewer-123 /opt/scout/deploy/demo-reset.sh
   ```

   Keep the cron line in a root-only file (`/etc/cron.d/` with mode 600 works) because it holds the owner password. `OWNER_USER` and `OWNER_PASSWORD` are the documented demo owner: if the seed has no accounts yet (for example a database copied from a desktop install), the script creates that owner with `POST /auth/setup` right after the restart, so the setup page is never left open; otherwise it signs in with them. Do not run the demo with `SCOUT_INSECURE_NO_AUTH=1`: visitors would get full write access instead of the read-only viewer.
6. Limit abuse at the proxy: keep the 12 MB body limit (or lower it), add the rate limit above with tighter numbers, and do not configure `SMTP_*` on the demo so nobody can trigger emails.

Anything a visitor does as viewer is read-only, but the credentials are public: assume anyone can browse the demo data, so seed it only with public tender information.
