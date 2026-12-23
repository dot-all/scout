# Installing and first launch

How to install the desktop app, what the first launch asks, and how to recover access. For the container image and the team server, see [deploy.md](deploy.md); for roles and sign-in, see [access.md](access.md).

## First launch on macOS, Windows and Linux

The installers are not signed yet, so the system asks once before the first launch:

- **macOS:** open the disk image, drag Scout to Applications, then right click Scout and choose **Open**, and **Open** again in the dialog. On recent macOS versions, if there is no Open button, go to **System Settings > Privacy & Security** and click **Open Anyway**.
- **Windows:** if SmartScreen says it protected your PC, click **More info**, then **Run anyway**. The installer needs no administrator rights; it installs for your user and adds Scout to the Start menu. It uses the Microsoft Edge WebView2 Runtime, which Windows 10 and 11 already include; if it is missing, the installer offers the download page.
- **Linux:** the AppImage needs GTK 3 and WebKitGTK from the system (`sudo apt install libwebkit2gtk-4.1-0 gir1.2-webkit2-4.1` on Debian and Ubuntu, `webkit2gtk4.1` on Fedora). Make it executable (`chmod +x Scout-linux-x86_64.AppImage`) and run it. The `.deb` declares those packages, so `sudo apt install ./scout_amd64.deb` pulls them in.

Each release has a `SHA256SUMS` file to check the downloads (`shasum -a 256 -c SHA256SUMS`).

## What the first launch asks

Scout asks how you want to use it:

- **Use only on this computer** (the default): Scout runs inside the app, with your data in the per-user folder of the system (`~/Library/Application Support/Scout`, `%APPDATA%\Scout`, `~/.local/share/scout`). The first time, it asks you to create your account (username and password), so no other program or web page on the computer can read or change your data. If you used a version without sign-in, your data is kept. You stay signed in for 7 days, or until 24 hours pass without opening Scout.
- **Connect to a team server**: enter the address of your organization's Scout server (`https://`, or `http://localhost` for testing). The window opens that server, where you sign in; users, roles and organizations come from the server and nothing runs on your computer. The app stores only the address, never passwords.

Change it later from the **Servidor > Cambiar servidor** menu or **Ajustes > Acerca de Scout**, or from a terminal with `scout desktop --server https://scout.example.com` or `scout desktop --local`.

## Forgot the password

Run the app with `--reset-owner-password YOUR_USERNAME` (on macOS `/Applications/Scout.app/Contents/MacOS/Scout --reset-owner-password YOUR_USERNAME`) to get a one-time password. On a server, run `scout reset-owner-password --username YOUR_USERNAME`. [access.md](access.md#recovering-access) has the command for each system.

## Your Mercado Público ticket

Scout loads data with a free personal ticket from Mercado Público. The app guides you through entering it in **Ajustes > Conexiones**; it is kept in the secure storage of your system and never shown again.

## Historical data (who won each tender)

The Map and the "who won" panels come from the monthly open-data files of ChileCompra, which are public and need no ticket. Load them from **Ajustes > Datos > Datos históricos de ChileCompra**:

- **Download automatically:** choose the last 1, 3, 6 or 12 months. Each month is about 17 MB to download and about 12 MB once stored; while it works Scout needs about 300 MB of free space and an internet connection. A progress bar shows the month and the percentage, and cancelling keeps what was already loaded. A month ChileCompra has not published is skipped and reported.
- **I already have the file:** choose the monthly `.zip` or `.csv` downloaded from [datos-abiertos.chilecompra.cl/descargas](https://datos-abiertos.chilecompra.cl/descargas).

From a terminal, `scout import-bulk lic_2026-11.csv` loads a file. On a team server the page is not available: use that command.
