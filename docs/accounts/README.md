# KotiBot Users (app)

The KotiBot portal on kotibot: sign-in, invitations and joining, account administration, the notification inbox, the Devices page for phone sync, and per-person vault enrollment. It runs as container `pivault-users`. Routes are in `app/urls.py`, logic in `subsystems/accounts/portal/`, and background docs in `app/docs/` (`VAULT.md`, `NOTIFICATIONS.md`).

## Deploy

Only the installer deploys this app. Build it on the deploy machine and run it:

```sh
python3 deploy/installer/build.py ~/Downloads/PiVault-Users-Install.sh
bash ~/Downloads/PiVault-Users-Install.sh
```

- It connects to `snx@192.168.4.90`, by IP only. It needs key access for that user, or it asks for the account password once and reuses it for SSH and sudo. No Docker or sudo runs on the deploy machine.
- Before any live route changes, it builds the image, runs the backend tests without network access, validates the candidate Compose and Caddy configuration, and backs up the configuration and the Users database. A failed start or failed HTTPS probe rolls back.
- It rewrites only its own marked blocks: the portal Caddy routes, the app HTTPS sites and the `kotibot-users` Compose service.
- It installs one systemd timer and coordinator, `kotibot-maintenance`, which runs nightly at 2:00 AM America/New_York. It is the only nightly job: it runs each enabled job in `/srv/disk1/kotibot/jobs` one at a time (client downloads, music, video, then any a person adds). The installer turns off every older nightly timer; a disabled video job stays off.
- The first successful install prints a 30-minute first-Admin invitation for `snx` when no Users identity exists. Reinstalls keep existing accounts.

## Accounts and access

- Single sign-on: where the compose file runs Pocket ID, the installer registers Paperless, Vaultwarden, Lychee and KotiBot with it and writes their settings (`deploy/installer/sso.py`). Nothing is copied by hand. The installer also keeps a lasting Pocket ID admin key in `pocket-id.env` and the portal's `native.json`, so the portal can make a new person's Pocket ID account (`integrations/pocket_id.py`); that key can manage every Pocket ID account. Local passwords keep working.
  - A person who joins is offered "Create my passkey" (a one-time link, valid one hour, home network). An email that already has a Pocket ID account is left alone and gets no link.
  - Paperless: each person connects their account once, under My Profile.
  - Lychee: each person links Pocket ID once, on their profile page; sign-in works from `https://photos.kotibot.lan`.
  - Vaultwarden: choose "Use single sign-on" (any organization identifier). Only existing vaults can sign in, and the master password still opens the vault. Its Pocket ID email must match, so the installer marks Pocket ID emails verified.
  - KotiBot: "Sign in with Pocket ID" on the sign-in page signs in the KotiBot account with the same verified email (`subsystems/security/pocket_id_login.py`). It works where `id.kotibot.app` is reachable, which is at home for now.
  - Music and Library: opening `https://music.kotibot.lan` or `https://library.kotibot.lan` in a browser signs in with Pocket ID, as the app user that person connected under Settings, Services (`subsystems/security/app_gate.py`, `deploy/installer/gate.py`). The installer sets it up after the KotiBot image with the gate is running; otherwise it leaves both apps as they were and says so. The password pages, the other addresses and the phone apps work as before. If KotiBot is down, the web pages on these two names are down too.
  - Jellyfin and RetroAssembly keep their own passwords.
- Settings, Services (`static/js/dashboard-services.js`, `subsystems/services`): one list of the homelab services. Everyone connects their own sign-ins inside each one. An Admin, from the home network only, can also switch a service on or off and share a sign-in, and can change the web address and port of Arcade, Theater and Wiki (web address only for Search). The other five are locked because a sign-in depends on their address. KotiBot writes one request in the Jobs folder; `services_host.py` on the Pi (installed by the installer, `kotibot-services.path`) checks it against a fixed list, acts, and undoes a move whose new address does not answer. Chosen names and ports are kept in `/srv/pi-server/config/users/services.json`, which the installer reapplies. Logins saved in the Password Manager under an old address are not updated.
- App sign-ins: each person connects their own Library, Arcade, Jukebox, Photos and Documents sign-in in KotiBot under Settings, Services. It is checked against the app first, kept in KotiBot's private state (`protected/app_sign_ins`), and dropped when the account is removed. No Pi scripts are needed; the older per-app credential files are still read. An Admin also saves each app's shared login once (Library, Arcade, Jukebox, Photos); everyone whose access is Shared gets its Home card with nothing to do, and a Music administrator login is refused (Library, Arcade and Photos are not checked for this, so choose a non-administrator account). The Pocket ID gate never signs a browser in to Library with the shared login. A person who joins with their own Photos account has that card connected too.
  - An account that existed before this is connected from unrelenting with `python3 deploy/connect/connect_app_logins.py`: it reads the logins from Password Manager with `bw` (the master password goes only to `bw`) and saves them in KotiBot.
- Admins assign name, role and service access in the five-step Add User wizard. When someone joins, the portal hands the account to KotiBot (one private file in the shared notifications folder, which KotiBot deletes once taken), so they can sign in there at once, with their individual Music and Documents cards connected. The hand-off holds the portal's password hash and, for an individual Music account, that app's password. An existing KotiBot account is not changed; it only gains sign-ins it lacks.
- Service access: Books, Games and Videos are Shared or No access. Music and Photos are Shared, Per user or No access. Contacts are KotiBot's own (CardDAV at `/dav/`), not a portal service. Documents is Per user or No access. Password Manager is always per person.
- Shared logins are one entry per service, held in the Admin's own Vaultwarden. Joining copies the entry into the new vault through a sealed copy. The scanned QR code and the typed code work the same: the portal gives the key for the shared logins with a valid code. Details are in `docs/VAULT.md`.
- Per-person Vaultwarden accounts use the same password as KotiBot. Key generation and encryption run in the browser. The server does not store the KotiBot password in plain text.
- Only the main KotiBot account is an administrator. Jellyfin, Navidrome and Paperless sub-accounts are never administrators.
- Invitation codes are six characters, case-insensitive, single-use, and expire after 30 minutes. They are stored as keyed digests.
- `python manage.py list_accounts` prints account names only, for each service.

## Client apps

- Each nightly run checks the official source of each client (Bitwarden Android, the Bitwarden Firefox add-on, F-Droid, AdAway, DAVx5, Jellyfin, Organic Maps and Vibrdrome) and downloads its newest stable release.
- Each download is checked for exact size, SHA-256 and archive structure, then published atomically. A failure keeps the current copy and raises a notification. An older release never replaces a newer one.
- Downloads never install on devices. Installing is a manual step. The Devices page pins which release phones sync to, and only releases approved in the Admin inbox can be pinned.
- Only hosts listed in `safe_url()` in `subsystems/accounts/portal/client_packages.py` are contacted, and only when Offline mode is off.

## Offline mode and certificate

- An Admin sets Internet jobs to Paused on the Network page (`/network`). While it is paused, the nightly job does nothing: client checks, downloads and the cinema step all pause without notices.
- The same page sets Ethernet and Wi-Fi each to Off, Internet or Local. Only one port can be Internet, and one must stay on. Saving records the choice; the Pi's network is not changed yet.
- Admins download the KotiBot root certificate from Settings, under PiVault Certificate (`/certificate`, `/certificate/ca.crt`). The page lists the steps for each browser and phone. Each device must trust it once.

## Notifications

The Admin bell holds approvals and failures: cinema file-size reviews, client update approvals and maintenance failures. Unread state is per admin, and decisions are shared. See `docs/NOTIFICATIONS.md`.

## Tests and checks

From `app/`, with a development-only secret that must never be used on kotibot:

```sh
PIVAULT_SECRET_KEY=dev-only-test-key PIVAULT_DATA=/tmp/pv-data python manage.py test portal
python manage.py check
python manage.py makemigrations --check --dry-run
```

From the repository root:

```sh
python -m unittest discover -s installer -p 'test*.py'
python -m unittest discover -s tools/check -p 'test*.py'
python tools/vault_compat.py /absolute/path/to/official/bw.js
```

- Python 3.12 or later. The installer tests need PyYAML.
- `vault_compat.py` also needs Node and OpenSSL. It runs the official Bitwarden CLI against an isolated local HTTPS fixture with TLS verification on. Fixture credentials are test-only.

## Secrets

Integration secrets live in root-managed files on pivault, outside the application image. Never commit or paste them.
