<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/lockup-dark.svg">
    <img src="brand/lockup.svg" alt="Scout" height="64">
  </picture>
</p>

<h3 align="center">Stop missing public contracts. Scout finds the tenders that fit your business, before the deadline passes.</h3>

<p align="center">
  Free and open source radar for Chilean public tenders (Mercado P&uacute;blico and Compra &Aacute;gil).<br>
  <a href="#download">Download</a> &middot; <a href="#run-with-docker">Run with Docker</a> &middot; <a href="README.es.md">Leer en espa&ntilde;ol</a>
</p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/inicio-dark.jpg"><img src="docs/media/screens/inicio-light.jpg" alt="Scout home: what needs your attention, what changed and how your radar is doing" width="900"></picture></p>

<!-- Demo video: drop the file in docs/media (see docs/media/README.md) and link it here. -->

## Why Scout

Every day hundreds of public tenders are published in Chile. Most small businesses never see the right one in time, or find it with two days left and no paperwork ready. The official site is made for browsing; Scout is made for **telling you**.

You say what your company sells. Scout does the watching, tells you what is worth bidding on, keeps you on schedule and remembers what happened last time.

## What you get

### Find only what fits
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/radar-dark.jpg"><img src="docs/media/screens/radar-light.jpg" alt="The radar lists open tenders and Compra Agil purchases that match your profile" width="900"></picture></p>

Tell Scout your keywords, regions, amount range and categories. Open tenders and Compra &Aacute;gil purchases come together, ranked by how well they match. Every day, nothing to search.

### Never miss a deadline
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/calendario-dark.jpg"><img src="docs/media/screens/calendario-light.jpg" alt="Calendar with the closing dates of the tenders you follow" width="900"></picture></p>

A calendar of everything you follow, a weekly email summary and a calendar feed for your phone. If a deadline is extended or a tender is suspended, Scout tells you under **What changed**. Each tender shows its key dates: site visit, questions, answers, opening and estimated award.

### Organize every bid
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/lista-dark.jpg"><img src="docs/media/screens/lista-light.jpg" alt="Board with the tenders you follow, from to review to awarded" width="900"></picture></p>

Follow tenders on a simple board, from *to review* to *awarded*. Keep notes, a document checklist and your own offer. Drag a card when the status changes.

### Learn from every tender
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/detalle-dark.jpg"><img src="docs/media/screens/detalle-light.jpg" alt="Tender detail with key dates, who awarded what in the past and your notes" width="900"></picture></p>

See who the agency usually buys from and for how much, who won when you lost and what price they offered, and which of your followed competitors dominate a buyer. A document vault keeps your certificates and warns before they expire.

### Know the market
<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/mapa-dark.jpg"><img src="docs/media/screens/mapa-light.jpg" alt="Map of which agencies buy what, from whom" width="900"></picture></p>

A map of who buys what, from whom and for how much, built from the public historical data.

### Work as a team
Sign-in with roles you define: built-in owner, manager, analyst and viewer, or your own, picked from a permission matrix and managed by your administrators, with an access audit log. Several organizations per account with a quick switcher, a shared profile, an activity log, and a propose-and-approve flow so nobody submits a bid without sign-off. Using Scout alone, you only create your own account on the first launch.

## Three ways to use it

| | For | How |
|---|---|---|
| **Desktop app** | One person or a small shop | Download, double click, done. macOS, Windows and Linux. Your data stays on your computer. |
| **Your own server** | A company that wants it in-house | One container image: `docker run` and it works. Sign-in and roles included. |
| **Hosted by us** | Teams that do not want to run anything | Coming soon. |

## Download

Scout comes three ways, all with sign-in and roles: a desktop app, a team server you run yourself from the container image, and the same server hosted by us (coming soon).

| System | File |
|---|---|
| macOS (Apple silicon) | [Scout-macos-arm64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-arm64.dmg) |
| macOS (Intel) | [Scout-macos-x64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-x64.dmg) |
| Windows 10 and 11 (64-bit) | [Scout-windows-x64-setup.exe](https://github.com/dot-all/scout/releases/latest/download/Scout-windows-x64-setup.exe) |
| Linux (x86_64), any distribution | [Scout-linux-x86_64.AppImage](https://github.com/dot-all/scout/releases/latest/download/Scout-linux-x86_64.AppImage) |
| Debian and Ubuntu (amd64) | [scout_amd64.deb](https://github.com/dot-all/scout/releases/latest/download/scout_amd64.deb) |

Each release also has a `SHA256SUMS` file to check the downloads (`shasum -a 256 -c SHA256SUMS`). All [releases](https://github.com/dot-all/scout/releases) are listed on GitHub.

<details>
<summary>First launch on macOS, Windows and Linux</summary>

The installers are not signed yet, so the system asks once before the first launch:

- **macOS:** open the disk image, drag Scout to Applications, then right click Scout and choose **Open**, and **Open** again in the dialog. On recent macOS versions, if there is no Open button, go to **System Settings > Privacy & Security** and click **Open Anyway**.
- **Windows:** if SmartScreen says it protected your PC, click **More info**, then **Run anyway**. The installer needs no administrator rights; it installs for your user and adds Scout to the Start menu. It uses the Microsoft Edge WebView2 Runtime, which Windows 10 and 11 already include; if it is missing, the installer offers the download page.
- **Linux:** the AppImage needs GTK 3 and WebKitGTK from the system (`sudo apt install libwebkit2gtk-4.1-0 gir1.2-webkit2-4.1` on Debian and Ubuntu, `webkit2gtk4.1` on Fedora). Make it executable (`chmod +x Scout-linux-x86_64.AppImage`) and run it. The `.deb` declares those packages, so `sudo apt install ./scout_amd64.deb` pulls them in.

</details>

On the first launch Scout asks how you want to use it:

- **Use only on this computer** (the default): Scout runs inside the app, with your data in the per-user folder of the system (`~/Library/Application Support/Scout`, `%APPDATA%\Scout`, `~/.local/share/scout`). The first time, it asks you to create your account (username and password), so no other program or web page on the computer can read or change your data. If you used a version without sign-in, your data is kept. You stay signed in for 7 days, or until 24 hours pass without opening Scout. Forgot the password? Run the app with `--reset-owner-password YOUR_USERNAME` (on macOS `/Applications/Scout.app/Contents/MacOS/Scout --reset-owner-password YOUR_USERNAME`) to get a one-time password; [docs/access.md](docs/access.md#recovering-access) has the command for each system.
- **Connect to a team server**: enter the address of your organization's Scout server (`https://`, or `http://localhost` for testing). The window opens that server, where you sign in; users, roles and organizations come from the server and nothing runs on your computer. The app stores only the address, never passwords.

Change it later from the **Servidor > Cambiar servidor** menu or **Ajustes > Acerca de Scout**, or from a terminal with `scout desktop --server https://scout.example.com` or `scout desktop --local`.

## Run with Docker

The team server (sign-in, roles and organizations) is published as a container image for `linux/amd64` and `linux/arm64`:

```sh
docker run -d --name scout -p 8000:8000 -v scout-data:/data ghcr.io/dot-all/scout
```

Open http://localhost:8000 and create the first administrator account. Everything (database, documents, encrypted settings) lives in the `scout-data` volume. Tags: `latest`, each version (`1.2.3`, `1.2`) and each commit (`sha-…`). To put it on the internet with HTTPS, see the deployment guide in `docs/deploy.md`.

## Frequently asked questions

**Does it cost anything?** No. Scout is free and open source (MIT). You need a free personal ticket from Mercado P&uacute;blico to load the data; the app guides you.

**Who sees my data?** Only you. In the desktop app everything stays on your computer. Scout is independent and is not affiliated with ChileCompra.

**Do I need to know how to program?** No. Install it like any app. The technical guide is for people who want to run it on a server or contribute.

**Can my whole team use it?** Yes, with the team server: sign-in, roles and permissions, several organizations.

**Which data does it use?** The public Mercado P&uacute;blico API and the open data files of ChileCompra.

## Roadmap

- [x] Radar for tenders and Compra &Aacute;gil, matching, alerts, weekly summary
- [x] Board, notes, checklists, history and post-mortems, competitor tracking
- [x] Calendar, key dates, change monitor, document vault
- [x] Desktop app for macOS, Windows and Linux, container image
- [x] Team mode with sign-in, organizations and bid approvals
- [x] Custom roles and permissions, managed by each organization's administrators, with an access audit log
- [ ] Hosted version
- [ ] Unit price benchmark, contract renewal radar
- [ ] Code signing and automatic updates for the desktop app

Details and discussion live in the [issues](https://github.com/dot-all/scout/issues).

## For developers

Architecture, running from source, the command line, backups and the deployment guide are in [docs/development.md](docs/development.md), [docs/access.md](docs/access.md) (roles, first sign-in, recovery) and [docs/deploy.md](docs/deploy.md). Commits follow [Conventional Commits](https://www.conventionalcommits.org); code and documentation are in English and the product interface is in Spanish. Issues and pull requests are welcome.

## License

[MIT](LICENSE)
