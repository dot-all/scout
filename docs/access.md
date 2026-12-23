# Access management

Scout always requires sign-in: `scout serve`, `scout serve --team` and the desktop app alike. A single person using Scout on their own computer is one organization with one owner; a team adds people and roles. Each organization manages its own people and roles from **Ajustes**, with no operator involvement.

## What needs a session

Every request needs a signed-in session except:

| Path | Why it is open |
|---|---|
| `/` and `/index.html` | the page itself, which shows the sign-in screen |
| `/health` | Docker health check, installer `--self-test`, desktop server probe |
| `GET /auth/state`, `POST /auth/setup`, `POST /auth/login` | first-run setup and sign-in |
| `/calendar/{token}.ics` | the subscribed calendar feed, protected by its secret token |

The guard denies by default, so a new route needs a session without anyone adding it to a list. Before the first owner exists, everything else answers `401 setup_required`; afterwards `401 sign_in_required`.

### Local and shared servers

`--team` no longer turns sign-in on (it is always on); it marks a **shared server**:

| | `scout serve` (and the desktop app) | `scout serve --team` |
|---|---|---|
| Sign-in | required | required |
| Answers to | `localhost`, `*.localhost` and IP addresses only (`421 unknown_host` otherwise) | any host name |
| Setup screen | asks for username and password; the organization gets the default name (*Mi organización*), which the owner can rename later | also asks for the organization name |
| `GET /auth/state` | `"shared": false` | `"shared": true` |

The host check closes DNS rebinding: a web page on a domain that resolves to `127.0.0.1` passes the same-origin check, but always sends its own host name. To reach a local server from another device by name rather than by IP address, use `--team`.

### Turning sign-in off for tests and demos

Only `SCOUT_INSECURE_NO_AUTH=1` in the process environment turns sign-in off (any other value, or the variable in `.env`, leaves it on). The engine then prints a warning block at startup, `GET /auth/state` answers `{"mode": "insecure", ...}`, and the page shows a red banner on every screen. Anyone who reaches the server can then read and change everything, including the stored Mercado Público ticket: never use it with real data. There is no switch in the page.

In code, `create_app` refuses to build an app without `access` unless `insecure_no_auth=True` is passed; the HTTP unit tests use that to test routes without signing in.

## Permissions

A role is a set of permissions. The catalogue is fixed in code (`scout.domain.access.Permission`); roles pick from it.

| Group | Permission | Allows |
|---|---|---|
| Tenders | `view` | Sign in and see opportunities, the list, documents, activity. Every role has it. |
| Tenders | `edit_list` | Save, discard and move tenders, notes, tracking, imports, watchlist. |
| Bids | `propose_bid` | Send a tender for approval. |
| Bids | `decide_bid` | Approve or reject proposals and set a tender to *Applied*. |
| Documents | `manage_documents` | Upload, replace and delete documents. |
| Settings | `manage_settings` | Mercado Público ticket, mail, calendar feed, organization profile, data refresh. |
| Administration | `manage_users` | Add, deactivate, reactivate and remove members, change their role, reset passwords, list and end their sessions, rename the organization. |
| Administration | `manage_roles` | Create, edit, duplicate and delete roles. |
| Administration | `view_audit` | Read the audit log. |

`manage_roles` and `view_audit` are new. Before, user administration was a single owner-only permission; it is now split in three so an organization can, for example, give an office manager `manage_users` without letting them redefine roles.

The server checks a permission on every request (`required_permissions` in `adapters/http/access.py`); hidden buttons in the page are a convenience only. `GET /roles` answers to `manage_roles` or `manage_users` (the users pane needs the list of roles to assign).

## Roles

Roles are data, stored per organization in the `roles` table (`id`, `organization_id`, `name`, `description`, `permissions`, `template`, `created_at`). Each new organization gets four built-in roles:

| Role | Permissions | Can be edited | Can be deleted |
|---|---|---|---|
| Owner (`owner`) | all, always | no | no |
| Manager (`manager`) | everything except the three administration permissions | yes | yes, if nobody uses it or members are moved |
| Analyst (`analyst`) | `view`, `edit_list`, `propose_bid`, `manage_documents` | yes | same |
| Viewer (`viewer`) | `view` | yes | same |

These are the same permissions the fixed roles had before, so nothing changes for existing members.

- The owner role is locked: it grants every permission, including any added to the catalogue later, and cannot be renamed, edited or deleted. Duplicate it to get an editable copy.
- Built-in roles keep a `template` key; while their name is the template key (`manager`), the page shows the translated name (*Administrador* / *Manager*). Renaming one stores the new name as typed.
- Role names are unique per organization (case-insensitive), 2 to 40 characters; descriptions up to 200.
- Deleting a role that members hold needs a target role (`DELETE /roles/{id}?reassign_to={id}`); members move in the same transaction.
- Roles belong to one organization. A role id from another organization is "unknown" everywhere (404).

## Guard rails

All enforced on the server, in `application/manage_members.py` and `application/manage_roles.py`:

- **Last owner.** Each organization keeps at least one active owner. The last one cannot be demoted, deactivated or removed.
- **No escalation.** You can only create or edit a role with permissions you hold yourself, and only assign roles whose permissions are a subset of yours. Only an owner can assign the owner role.
- **Rank.** You cannot act on a member whose role has permissions you lack (change role, reset password, deactivate, remove, list or end sessions). Owners can only be managed by owners.
- **Lockout.** An edit or deletion that would leave no active member with `manage_users` or `manage_roles` is refused. Because an active owner always holds both, this is a second line of defence. The page warns before saving when you remove an administration permission from the role you hold, or when members of the role will lose permissions.
- **Yourself.** You cannot deactivate your own account (leave the organization instead).
- **Shared accounts.** An account can belong to several organizations. An administrator can reset its password only if they also manage it in every other organization it belongs to; otherwise the server answers `shared_account`, so one organization cannot take over an account another one relies on.

## Accounts and organizations

- Usernames are global (one account, several organizations). Adding an existing username to an organization only adds a membership; the account keeps its password.
- Deactivation is per organization (`memberships.deactivated_at`). A deactivated member cannot enter that organization, their sessions there end at once, and they stay listed (greyed out) so they can be reactivated. If no active organization remains, sign-in fails with the generic error.
- Removing a member deletes the membership; when the account has no membership left, the account is deleted too.

## First run

1. **Setup page.** While the database has no users, the page shows *Crea tu cuenta* / *Create your account* and asks for a username and a password (and, on a shared server, the organization name). This also happens the first time an existing database from a version without sign-in is opened: all its data is kept as it was. The first organization is organization 1, whose follows, tracking, documents, watchlist, digest subscription, calendar feed and ticket already live in the main database file and data folder, so nothing is moved. A business profile kept in the browser by those versions is saved to the server the first time the owner signs in, if the server has none yet. Creating the owner, the organization, its roles and the membership is one SQLite `BEGIN IMMEDIATE` transaction that first checks that no user exists, so two simultaneous setups cannot both succeed: the second gets `409 setup_done` (covered by `test_simultaneous_setups_create_a_single_owner`).
2. **Hosted bootstrap.** A provider can create the owner from the environment so the setup page is never exposed:

   | Variable | Meaning |
   |---|---|
   | `SCOUT_BOOTSTRAP_OWNER` | username of the first owner |
   | `SCOUT_BOOTSTRAP_PASSWORD` | its initial password (password policy applies) |
   | `SCOUT_BOOTSTRAP_ORGANIZATION` | optional organization name |

   They are read once when `scout serve` starts (with or without `--team`), only from the process environment (not from `.env`), only if there are no users, and are removed from the process environment after reading. The values are never printed: on success the log says only that an owner was created; on a weak password it names the error type. The bootstrapped owner must choose a new password at first sign-in, so the provider's copy stops working. Remove the variables from the deployment afterwards.

## Temporary passwords and the first sign-in

- Adding a new account or resetting a password gives the administrator a one-time temporary password (four groups of four characters, for example `kq7m-x2pd-9fhr-c4tn`), shown once in a dialog with a copy button. Scout does not store it in clear and cannot show it again. There is no email invitation.
- The account is marked `must_change_password`. Until the person chooses a password, every request except `/auth/state`, `/auth/password` and `/auth/logout` answers `403 password_change_required`, enforced by the middleware, and the page shows only the *Elige tu contraseña* screen. The new password must differ from the temporary one.
- The API still accepts a `password` in `POST /users` and `PUT /users/{id}/password` (for scripts such as `deploy/demo-reset.sh`); it is treated as a temporary password too.

## Password policy

In `domain/password_policy.py`, with the same rule on the server and messages in Spanish and English in the page:

- at least 10 and at most 200 characters;
- not in a short list of common passwords (`1234567890`, `contraseña123`, `qwertyuiop`, `password123` and similar) and not made of one or two repeated characters;
- not equal to the username (ignoring case and spaces).

The server answers `422` with `password_too_short`, `password_too_long`, `password_too_common` or `password_matches_username`.

## Sign-in and sessions

- **Generic errors.** Wrong password, unknown user, deactivated member and account without an organization all answer `401 invalid_credentials`. An unknown username is still hashed against a decoy so the timing matches.
- **Rate limits.** 5 failed attempts per username and 30 per client address within 5 minutes; after that `429 too_many_attempts` until the window passes. Behind a proxy the address is the one uvicorn reports; in the Compose setup `FORWARDED_ALLOW_IPS=*` makes it the visitor's address (the engine port is internal only).
- **Rotation.** Every sign-in issues a new token and deletes the session cookie sent with it. Changing your password ends all your sessions and issues a new one for the current browser.
- **Expiry.** A session ends after 24 hours without requests (idle) and 7 days after sign-in (absolute), whichever comes first. Expired sessions are purged on each sign-in. The cookie carries both `Max-Age` and `Expires` for those 7 days, so browsers and the desktop window keep it on disk across restarts; the server still ends the session after 24 idle hours.
- **Self-service.** *Ajustes → General → Mi contraseña* changes your password (the current one is required). *Ajustes → Sesiones* lists your sessions (browser, address, organization, start, last activity) with *Cerrar* per session and *Cerrar sesión en todos lados*.
- **Administrators** see each member's last sign-in and can list and end that member's sessions in the organization (*Usuarios → Sesiones*).

Session tokens are random 256-bit values; only their SHA-256 is stored. The cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` over HTTPS. Writes need the `X-Scout-Request: 1` header and a same-origin `Origin`.

## Audit log

Access events go to the `access_events` table in the main database, per organization, with time, actor, target, detail and client address:

`setup_completed`, `owner_provisioned`, `owner_recovered`, `sign_in`, `sign_in_failed`, `sign_in_blocked`, `sign_out`, `sign_out_everywhere`, `password_changed`, `password_reset`, `session_revoked`, `role_created`, `role_updated` (with the permissions added and removed), `role_deleted`, `member_added`, `member_removed`, `member_role_changed`, `member_deactivated`, `member_reactivated`, `organization_created`, `organization_renamed`.

Failed and blocked sign-ins are recorded in every organization the account belongs to; attempts on usernames that do not exist are not stored, and a blocked account is recorded once per window. *Ajustes → Auditoría* (permission `view_audit`) shows them newest first, 50 per page, filtered by event, actor and target. API: `GET /audit?action=&actor=&target=&page=`.

## Recovering access

The sign-in screen explains this under *¿Olvidaste tu contraseña?*. A member who forgets the password asks someone with `manage_users` for a new temporary one (**Ajustes → Usuarios**). If the last owner forgets it, run on the computer or server that holds the database file:

```sh
scout reset-owner-password --username ana --db /data/scout.db
# Docker: docker compose exec engine scout reset-owner-password --username ana
```

The desktop app has the same as an option of the app itself, on the database the app uses:

| System | Command |
|---|---|
| macOS | `/Applications/Scout.app/Contents/MacOS/Scout --reset-owner-password ana` |
| Windows | `"%LOCALAPPDATA%\Programs\Scout\Scout.exe" --reset-owner-password ana` (the result is shown in a message box) |
| Linux, `.deb` | `scout --reset-owner-password ana` |
| Linux, AppImage | `./Scout-linux-x86_64.AppImage --reset-owner-password ana` |

It prints a one-time temporary password, ends the account's sessions, reactivates the account's owner memberships and records `owner_recovered`. It works only for accounts that are owner in at least one organization and only on the local database file (there is no HTTP equivalent), so it needs shell access to the server.

## Upgrading an existing database

The schema migrates when the engine opens the database, in one transaction, without a separate step:

- the `roles` and `access_events` tables are created;
- every organization gets its four built-in roles, and each membership's old `role` text is mapped to the matching role id (unknown values map to viewer);
- users gain `must_change_password` and `last_sign_in_at`, memberships gain `role_id` and `deactivated_at`, sessions gain a public id, start, last activity, address and browser.

Existing users, memberships and sessions keep working (tested with a database created by the previous schema). The old `memberships.role` column is still written, holding the built-in key or `viewer` for custom roles, so an older engine opened on a newer database falls back to the least privilege rather than failing. Downgrading is not otherwise supported: restore a backup.

## API summary

| Method and path | Permission |
|---|---|
| `GET /health`, `GET /auth/state`, `POST /auth/setup`, `POST /auth/login`, `GET /calendar/{token}.ics` | none |
| `POST /auth/logout`, `PUT /auth/password`, `GET/DELETE /auth/sessions[/{id}]` | signed in |
| `GET /users`, `POST /users`, `PUT /users/{id}`, `PUT /users/{id}/password`, `POST /users/{id}/deactivate`, `POST /users/{id}/reactivate`, `DELETE /users/{id}`, `GET/DELETE /users/{id}/sessions[/{session}]` | `manage_users` |
| `GET /roles`, `GET /roles/catalogue` | `manage_roles` or `manage_users` |
| `POST /roles`, `PUT /roles/{id}`, `POST /roles/{id}/duplicate`, `DELETE /roles/{id}` | `manage_roles` |
| `GET /audit` | `view_audit` |

`POST /users` and `PUT /users/{id}` take `role_id`, or `role` with a built-in key (`owner`, `manager`, `analyst`, `viewer`) for scripts.
