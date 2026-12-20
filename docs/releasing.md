# Releasing

## Version

The version lives in one place, `apps/engine/pyproject.toml`. The app reads it at run time (`scout.__version__`), `/health` reports it, **Ajustes > Acerca de Scout** shows it, and the build writes it into the macOS bundle, the Windows installer and the `.deb`.

## Cut a release

1. Bump `version` in `apps/engine/pyproject.toml` (semantic versioning: `1.2.3`, or `1.2.3-rc.1` for a pre-release).
2. Refresh the lock file so `uv sync --locked` keeps passing: `cd apps/engine && uv lock`.
3. Commit both files on `main` (for example `chore: release 1.2.3`) and merge.
4. Tag that commit and push the tag:

   ```sh
   git tag v1.2.3
   git push origin v1.2.3
   ```

The tag must be `v` plus the pyproject version; the workflow stops if they differ.

## What CI produces

Pushing the tag runs two workflows.

**Release** (`.github/workflows/release.yml`) builds the PyInstaller bundle from `apps/engine/packaging/scout.spec` on each system, one job each, independent of the others:

| Runner | Asset |
|---|---|
| `macos-15` (arm64) | `Scout-macos-arm64.dmg` |
| `macos-15-intel` (x86_64) | `Scout-macos-x64.dmg` |
| `windows-latest` | `Scout-windows-x64-setup.exe` (Inno Setup, `packaging/windows/scout.iss`) |
| `ubuntu-22.04` | `Scout-linux-x86_64.AppImage` and `scout_amd64.deb` (`packaging/linux/build_linux.sh`) |

Each job runs `Scout --self-test` against what it built (the bundle, the mounted disk image, the installed Windows app, the AppImage and the installed `.deb`) and fails if `/health` does not answer. A self-test starts the server on a free port with a throwaway database and never opens a window. Each job uploads its files as a workflow artifact; a last job attaches them all to the GitHub release for the tag, with a `SHA256SUMS` file and release notes listing the merged pull requests. Tags with a `-` (such as `v1.2.3-rc.1`) become pre-releases.

Linux builds on Ubuntu 22.04 so the bundle runs on that and newer glibc versions. The window uses the system WebKitGTK: the `.deb` depends on GTK 3 and WebKitGTK 4.1 (or 4.0), and the AppImage expects them on the system.

**Image** (`.github/workflows/image.yml`) builds `deploy/Dockerfile` with `apps/engine` as context for `linux/amd64` and `linux/arm64` and pushes `ghcr.io/dot-all/scout` with the tags `1.2.3`, `1.2`, `sha-<commit>` and `latest` (not for pre-releases). On pull requests that touch the engine or `deploy/` it only builds for amd64, starts the container and waits for its health check; nothing is pushed.

Both workflows can also be started by hand from the Actions tab (**Run workflow**). A manual Release run uploads the artifacts to the run but creates no GitHub release; a manual Image run pushes the `sha-` tag.

The first image push creates the `scout` package on GitHub as private; make it public once in the package settings so `docker pull` works without signing in.

## Build locally

macOS: `cd apps/engine && packaging/build_macos.sh` produces `dist/Scout.app` and `dist/Scout.dmg`, signed ad hoc. Check it with `dist/Scout.app/Contents/MacOS/Scout --self-test`.

Windows and Linux follow the same steps as their CI jobs: `uv sync --locked --extra desktop --group build`, `uv run --no-sync pyinstaller packaging/scout.spec --noconfirm`, then `iscc /DAppVersion=1.2.3 packaging\windows\scout.iss` or `packaging/linux/build_linux.sh 1.2.3`. On Linux, install the GTK and WebKitGTK development packages and `pygobject` first (see the workflow).

## Follow-ups

### Code signing and notarization

The signing steps are already in the release workflow and are skipped while their secrets are absent. Add these repository secrets (Settings > Secrets and variables > Actions) to turn them on.

macOS (needs an Apple Developer Program membership and a Developer ID Application certificate):

| Secret | Value |
|---|---|
| `MACOS_CERTIFICATE_P12_BASE64` | the Developer ID Application certificate and key exported as `.p12`, base64 encoded |
| `MACOS_CERTIFICATE_PASSWORD` | the password of that `.p12` |
| `MACOS_SIGNING_IDENTITY` | the identity name, such as `Developer ID Application: Name (TEAMID)` |
| `APPLE_ID` | the Apple ID email used for notarization |
| `APPLE_TEAM_ID` | the 10 character team id |
| `APPLE_APP_SPECIFIC_PASSWORD` | an app-specific password for that Apple ID |

With the certificate the app is signed with the hardened runtime and `packaging/macos/entitlements.plist`; with the Apple ID as well, the disk image is notarized and stapled, and Gatekeeper stops warning.

Windows (needs an Authenticode code signing certificate):

| Secret | Value |
|---|---|
| `WINDOWS_CERT_PFX_BASE64` | the certificate and key as `.pfx`, base64 encoded |
| `WINDOWS_CERT_PASSWORD` | the password of that `.pfx` |

Both `Scout.exe` and the installer are signed with `signtool` and a timestamp. SmartScreen still warns until the certificate builds reputation, unless it is an EV certificate. Certificates kept in a cloud HSM (Azure Trusted Signing, for example) need a different signing step instead of these two secrets.

Linux packages are not signed; the `SHA256SUMS` file is the integrity check.

### Automatic updates

Not implemented. A small first step is to have the desktop app compare its version with the latest GitHub release (`https://api.github.com/repos/dot-all/scout/releases/latest`) and offer the download page. Full in-place updates would need signed builds first (Sparkle on macOS, a re-run of the installer on Windows, AppImageUpdate on Linux).

### Other

- A universal macOS build (one `.dmg` for both architectures) needs universal2 wheels for every native dependency; two builds are simpler for now.
- A Linux arm64 build could run on `ubuntu-22.04-arm` with the same steps.
