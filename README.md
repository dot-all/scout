<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/lockup-dark.svg">
    <img src="brand/lockup.svg" alt="Scout" height="64">
  </picture>
</p>

<h1 align="center">Say what you sell.<br>Scout finds where to bid.</h1>

<p align="center">
  The free, open source way to search and follow public tenders and Compra &Aacute;gil purchases in Chile.<br>
  For small businesses that want to win more contracts without watching a portal all day.
</p>

<p align="center">
  <a href="https://github.com/dot-all/scout/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/dot-all/scout?style=flat-square&color=4338CA&label=release"></a>
  <a href="https://github.com/dot-all/scout/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/dot-all/scout/ci.yml?branch=main&style=flat-square&label=CI"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-14122E?style=flat-square"></a>
  <img alt="macOS, Windows and Linux" src="https://img.shields.io/badge/macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-14122E?style=flat-square">
</p>

<p align="center">
  <a href="#download"><b>Download</b></a> &nbsp;&middot;&nbsp;
  <a href="#features">Features</a> &nbsp;&middot;&nbsp;
  <a href="#three-ways-to-run-it">Run it your way</a> &nbsp;&middot;&nbsp;
  <a href="#faq">FAQ</a> &nbsp;&middot;&nbsp;
  <a href="README.es.md">Leer en espa&ntilde;ol</a>
</p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/oportunidades-dark.jpg"><img src="docs/media/screens/oportunidades-light.jpg" alt="Scout lists the open tenders and Compra Agil purchases that match your business, ranked by fit" width="920"></picture></p>

<!-- Demo video: drop the file in docs/media (see docs/media/README.md) and link it here. -->

## Stop searching. Start bidding.

Every day hundreds of public tenders are published in Chile. Most small businesses never see the right one in time, or find it with two days left and no paperwork ready. The official site is made for browsing. Scout is made for **telling you**.

You say what your company sells and where. Scout searches Mercado P&uacute;blico for you, ranks what fits, follows each opportunity until it closes and warns you when something changes.

<table>
<tr>
<td width="33%" valign="top"><h3>1. Say what you sell</h3>Keywords, regions, amounts and categories. That is the whole setup.</td>
<td width="33%" valign="top"><h3>2. Scout finds it</h3>Tenders and Compra &Aacute;gil together, every day, ranked by how well they fit.</td>
<td width="33%" valign="top"><h3>3. You never miss out</h3>Deadlines, extensions and suspensions reach you before they cost you a bid.</td>
</tr>
</table>

## Features

### Find only what fits

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/inicio-dark.jpg"><img src="docs/media/screens/inicio-light.jpg" alt="Scout home: what needs your attention, what changed and your open opportunities" width="920"></picture></p>

Open tenders and Compra &Aacute;gil purchases arrive together, ranked by match. Your home screen shows what needs attention today, what changed and what is closing soon.

### Never miss a deadline

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/calendario-dark.jpg"><img src="docs/media/screens/calendario-light.jpg" alt="Calendar with the closing dates of the tenders you follow" width="920"></picture></p>

A calendar of everything you follow, a weekly email summary and a feed for your phone. If a deadline is extended or a tender is suspended, **What changed** tells you. Every tender shows its key dates: site visit, questions, answers, opening and estimated award.

### Organize every bid

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/lista-dark.jpg"><img src="docs/media/screens/lista-light.jpg" alt="Board with the tenders you follow, from to review to awarded" width="920"></picture></p>

A simple board from *to review* to *awarded*, with notes, a document checklist and your own offer. Drag a card when the status changes.

### Learn from every tender

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/detalle-dark.jpg"><img src="docs/media/screens/detalle-light.jpg" alt="Tender detail with key dates, who awarded what in the past and your notes" width="920"></picture></p>

See who an agency usually buys from and for how much, who won when you lost and at what price, and which competitors dominate a buyer. A document vault keeps your certificates and warns you before they expire.

### Know the market

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/media/screens/mapa-dark.jpg"><img src="docs/media/screens/mapa-light.jpg" alt="Map of which agencies buy what, from whom" width="920"></picture></p>

A map of who buys what, from whom and for how much, built from public historical data.

### Work as a team

Sign-in with roles you define (owner, manager, analyst, viewer or your own), several organizations per account, a shared profile, an activity log and a propose-and-approve flow so nobody submits a bid without sign-off. Using Scout alone, you only create your own account on the first launch.

## Three ways to run it

| | For | How |
|---|---|---|
| **Desktop app** | One person or a small shop | Download, double click, done. macOS, Windows and Linux. Your data stays on your computer. |
| **Your own server** | A company that wants it in-house | One container image: `docker run` and it works. Sign-in and roles included. |
| **Hosted by us** | Teams that do not want to run anything | Coming soon. |

## Download

| System | File |
|---|---|
| macOS (Apple silicon) | [Scout-macos-arm64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-arm64.dmg) |
| macOS (Intel) | [Scout-macos-x64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-x64.dmg) |
| Windows 10 and 11 (64-bit) | [Scout-windows-x64-setup.exe](https://github.com/dot-all/scout/releases/latest/download/Scout-windows-x64-setup.exe) |
| Linux (x86_64), any distribution | [Scout-linux-x86_64.AppImage](https://github.com/dot-all/scout/releases/latest/download/Scout-linux-x86_64.AppImage) |
| Debian and Ubuntu (amd64) | [scout_amd64.deb](https://github.com/dot-all/scout/releases/latest/download/scout_amd64.deb) |

The installers are not signed yet, so your system asks once before the first launch. [Step by step for each system](docs/install.md#first-launch-on-macos-windows-and-linux). All [releases](https://github.com/dot-all/scout/releases) are on GitHub with checksums.

### Or run it with Docker

```sh
docker run -d --name scout -p 8000:8000 -v scout-data:/data ghcr.io/dot-all/scout
```

Open http://localhost:8000 and create the first administrator account. Everything lives in the `scout-data` volume. The image supports `linux/amd64` and `linux/arm64`. To put it on the internet with HTTPS, see the [deployment guide](docs/deploy.md).

## FAQ

<details>
<summary><b>Does it cost anything?</b></summary>

No. Scout is free and open source (MIT). You need a free personal ticket from Mercado P&uacute;blico to load the data; the app guides you.
</details>

<details>
<summary><b>Who sees my data?</b></summary>

Only you. In the desktop app everything stays on your computer behind your own account. Scout is independent and is not affiliated with ChileCompra.
</details>

<details>
<summary><b>Do I need to know how to program?</b></summary>

No. Install it like any app. The technical guides are for people who want to run it on a server or contribute.
</details>

<details>
<summary><b>Can my whole team use it?</b></summary>

Yes, with the team server: sign-in, roles and permissions, and several organizations.
</details>

<details>
<summary><b>Which data does it use?</b></summary>

The public Mercado P&uacute;blico API and the open data files of ChileCompra.
</details>

<details>
<summary><b>I forgot my password</b></summary>

Ask whoever administers your Scout. If you are the owner, [here is how to recover access](docs/install.md#forgot-the-password).
</details>

## Community

Ideas and questions live in [Discussions](https://github.com/dot-all/scout/discussions); bugs go to [Issues](https://github.com/dot-all/scout/issues). Pull requests are welcome: start with the [developer guide](docs/development.md) ([architecture](docs/development.md), [access and roles](docs/access.md), [deployment](docs/deploy.md)). Commits follow [Conventional Commits](https://www.conventionalcommits.org); code and documentation are in English and the product interface is in Spanish.

<p align="center"><sub>Scout is released under the <a href="LICENSE">MIT license</a>.<br>Not affiliated with ChileCompra or Mercado P&uacute;blico.</sub></p>
