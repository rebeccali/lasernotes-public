# LaserNotes guide

[Set up your iPhone](../README.md) · [Server setup](#set-up-the-server) · [Pairing key](#pairing-key) · [Development](#build-and-check)

## Set up the server

The server runs Python 3.9 or newer. The included installer and automatic updater use macOS LaunchAgents. For this setup, install Git and Tailscale and clone the project outside the vault using the account that owns the vault. Connect your devices to the same Tailscale network and restrict access to the server’s HTTPS port to your account.

To add a browser and mobile access route alongside Tailscale, see [Cloudflare Tunnel and Access](cloudflare.md).

Run these steps once from the project folder on the server. Skip them when adding a phone to an existing notebook.

1. Run `tailscale serve --bg 8731` and copy the HTTPS origin it prints. This uses the default HTTPS route on this machine. If it already hosts another service there, configure a dedicated HTTPS port, for example `tailscale serve --bg --https=8443 8731`, and include that port in the origin. [Tailscale Serve CLI](https://tailscale.com/docs/reference/tailscale-cli/serve)
2. Run the following commands, substituting your existing vault directory and the exact origin. Save the printed pairing key in your password manager.

   ```sh
   python3 server/laser.py setup --vault "/path/to/Your Vault" --origin "https://notebook.example"
   python3 scripts/install-mac.py
   ```

3. Open the HTTPS address in your browser and enter the pairing key. For an iPhone, follow the [iOS setup instructions](../README.md). On Android, install the signed APK, tap **Connect** and enter the same address and key.

The installer starts two user LaunchAgents. The server listens on 127.0.0.1:8731. The backup job snapshots Markdown every five minutes. Both run while the server account is logged in. Keep the vault available locally and the server awake when you need remote access. For startup errors, check `~/Library/Application Support/LaserNotes/server.log` or `backup.log`. Run the installer again after moving the project or changing Python installations.

## Pairing key

Server setup prints the key once. The server stores only its hash. Check your password manager or ask the person who set up the notebook for the key.

To replace a lost key, sign in to the web notebook as the server owner. Select your name → [Manage users](sharing.md#manage-users-in-the-browser) → **Regenerate key** for the affected user. Only that user needs to pair again. Save the replacement key before closing the dialog.

If the owner is locked out, run the following commands from the project folder on the server to replace the owner key. Save it in a password manager. Restarting the service signs all browsers out.

```sh
python3 server/laser.py rotate-key
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

## Deploy automatically from GitHub

On the server, use a dedicated clean checkout of this code repository on `main`. Set up read access to GitHub for the account that runs LaserNotes. Run the installer from that checkout to point the running service at it and enable automatic updates.

```sh
git pull --ff-only origin main
python3 scripts/install-mac.py --auto-deploy
```

The deploy agent checks GitHub every minute while that account is logged in. It runs the server tests before accepting a new revision from `main`, then restarts LaserNotes and checks the local web page. If that check fails, it restores the previous code and restarts again. Deploys use the existing notebook data directory. A restart requires browsers to pair again.

The server owner can start that same deploy job immediately from the web notebook. Select your name → **Check for updates**.

Check `~/Library/Application Support/LaserNotes/deploy.log` for deployed revisions and errors.

## Connect a private GitHub backup

The code repository and the notebook repository have different contents. On the server, LaserNotes creates a dedicated Git repository under its application data directory. It snapshots only top-level, visible Markdown files in the vault’s LaserNotes folder. Photos and credentials live outside that repository.

Create an **empty private** GitHub repository for the notebook. Configure an SSH deploy key with write access to that repository on the server. Verify GitHub’s SSH host key and confirm the SSH identity works for the account running the agents. Then run once:

```sh
python3 scripts/backup.py --github git@github.com:YOUR-ACCOUNT/YOUR-PRIVATE-NOTES.git
```

Subsequent snapshots push automatically. A failed push leaves local commits available for retry. Remote divergence stops the push. GitHub serves as version history and backup. Edit the vault on the server, or use Obsidian’s own vault sync to deliver edits there. To recover from Git, copy desired Markdown files from a checked-out snapshot’s `notes/` folder into the vault’s `LaserNotes/` folder. Back up the separate photos folder with the server’s normal backups.

## Obsidian, storage and conflicts

Setup creates `LaserNotes/` beneath the vault you select. Each note is an ordinary UTF-8 Markdown file with a title heading, body and a trailing HTML comment containing its stable ID, color, pin and archive state. Obsidian hides the comment in reading view. Preserve it when editing or renaming files. Newly created top-level Markdown files in this folder appear on refresh. Keep duplicate files with the same embedded ID out of this folder.

In the web notebook, switch between **Grid view** and **List view** beside **New note**. The browser remembers your preference. Small screens use a single column. Check off tasks directly on a card, or open it to edit the full note. Select **Save** to keep your edits. Use the pin icon to pin or unpin, or **Clear checked items** to remove completed checklist rows. **Archive**, **Trash**, and **Restore** save your edits and move the note. Press Escape or select **Close** to leave the editor.

The web notebook refreshes every 15 seconds while visible outside the editor. The server checks a SHA-256 revision before replacing a file. On a stale revision, the clients retry on the same note. Edits to different fields survive together. If two clients edit the same field, the last successful submission wins, even if an offline device reconnects much later. The entire body, including checkboxes, counts as one field. A file removed from the vault stays deleted. Older Android edits queued before upgrading may replace all fields on the first sync. Trash is reversible and still represented in the vault and Git history. Discarded content can also persist in older backups.

On macOS, the server stores private configuration, separate photo bytes and the backup repo in `~/Library/Application Support/LaserNotes`. Android encrypts its pairing key with Android Keystore, uses app-private storage and disables app backups. Browser sessions use Secure, HTTP-only, SameSite cookies and expire after seven days or a server restart. The deployment assumes a trusted server account and a private tailnet. Use device locks and disk encryption to protect local notes and widget contents.

## Use the iPhone app

Choose **Note** or **List**, then type in the Markdown editor. **Format** edits selected lines or the link under the cursor. **List view** opens links, toggles checkboxes and lets you drag the grip horizontally to change indentation. **Scale recipe** previews changes before applying them. Tap the pin icon to pin or unpin. Use **Archive** or **Trash** to move the note, or **Restore** to bring it back. **Clear checked items** appears when a checklist has completed items. Pick a cover from Photos or Files. Imported images are re-encoded as JPEG and queued locally until sync.

Use **Connect** with your HTTPS origin and pairing key. Connecting uploads local notes and photos. The key stays in the device Keychain. Pull down or tap the sync status to retry. Edits save locally before sync. The system schedules background refresh opportunistically and locked devices may defer sync until unlock. Add the small, medium or large widget from the iOS widget gallery. The widget opens pinned and recent notes, creates notes and lists, and can toggle tasks offline. Widget edits sync on the next app refresh.

## Android and widget

Install a signed **LaserNotes.apk** on Android 9 or newer. The release is non-debuggable. To rebuild it, use JDK 17, Android SDK platform 36 and Build Tools 35.0.0:

```sh
(cd android && ./gradlew assembleRelease)
scripts/sign-android.sh
```

The personal release key and certificate are stored on the build Mac in `~/Library/Application Support/LaserNotes Signing/`, outside Git. Back up this directory securely. Android requires the same signing identity for updates. On a fresh build machine, restore this directory before signing an update. Use `scripts/sign-android.sh --init` only when creating a new signing identity. For development, `./gradlew assembleDebug` in the Android project builds an APK with a separate development signature.

For automatic publishing, use [Release APKs from GitHub Actions](#release-apks-from-github-actions). For a manual update, build with `./gradlew assembleRelease -PreleaseVersionCode=NUMBER` and sign with the existing key. Choose a number higher than the version code installed on the phones you are updating. Coordinate manual version codes with the Actions formula before resuming automatic releases. Copy the signed APK to the server. From the account that runs LaserNotes, place it in the app data directory by copying to a temporary filename there and renaming it to `LaserNotes.apk`.

```sh
data="$HOME/Library/Application Support/LaserNotes"
cp /path/to/signed/LaserNotes.apk "$data/LaserNotes.apk.next"
mv "$data/LaserNotes.apk.next" "$data/LaserNotes.apk"
```

In the web notebook, select your name and choose **Install on Android → Download Android APK** for the first installation or update. In version 1.2 and later, use **Download update** in the Android app and confirm the installation in Android. The first time, Android asks you to allow installations from LaserNotes. APK downloads use the existing pairing credentials. Publishing a new file takes effect on the next download.

- Tap **＋ Note** or **☑ List** for immediate capture. Notes save locally as you type. Sync runs after edits, on opening the notebook, and periodically when Android permits background jobs. Tap the status line to retry.
- In both the Android and web editors, type directly in the note and tap a checkbox to toggle it. Pick from seven note color swatches (paper, sage, apricot, sky, lilac, rose and butter).
- Drag a checklist or bullet row’s six-dot grip (`⠿`) horizontally to indent or outdent it while preserving Markdown spacing, or use **Format ▾** on Android (Bullet, Indent, Outdent, Link, Photo) and the toolbar buttons on the web. To rename a link, place the cursor in it and tap **Link**.
- Tap the pin icon to pin or unpin. Use **Archive**, **Trash**, or **Restore** to move a note. **Clear checked items** removes completed checklist rows.
- Tap **Widget** in the Android app bar (or long-press the home screen and choose **Widgets → LaserNotes**) to add the resizable home-screen widget. It scrolls through up to three active notes, pinned first and then most recently changed, with direct checkbox toggles in each note. At one column (1×3) it uses compact padding, wrapping titles and one preview line per note. At wider sizes (up to 4×4 and beyond) it shows up to three preview lines per note plus quick actions and a header button that opens the full notebook.
- Add JPEG, PNG or WebP photos up to 6 MiB each. On Android, choose **Format → Photo → Photo library** to open the system photo picker, or **Browse files** for Drive and other file sources. On supported Android 13 and newer devices, the photo picker can show backed-up Google Photos after you enable access in Google Photos. [Google Photos photo picker settings](https://support.google.com/photos/answer/14442861)
- On the web, each note can show one cover photo above its title. Open **Note tools** to upload, paste, replace, or remove the cover. You can also paste an image directly into the note. Choose **Save** to keep the change. Existing attachments stay in the photo archive.
- The Android editor displays the cover above the title. Tap the cover to view the full photo. Android queues imported photos while offline. Photos from other devices download when the note is opened online.

## Release APKs from GitHub Actions

On pushes to `main`, the **Release Android APK** workflow builds and signs the APK with the existing Android release identity. The APK is public on GitHub and contains no secrets. Enter the Cloudflare service token and pairing key at runtime. Releases accumulate, one per merge to `main`, with `LaserNotes.apk` and `LaserNotes.apk.sha256` attached to each `android-<versionCode>-<short SHA>` tag. If either signing secret is missing, the workflow posts a notice and skips the release.

To remove an old release, open it on the repository's **Releases** page and select **Delete**.

### Set the signing secrets

On the build Mac, authenticate the GitHub CLI as a repository administrator. Upload the contents of the existing PEM files as two repository Actions secrets.

```sh
keydir="${LASER_SIGNING_DIR:-$HOME/Library/Application Support/LaserNotes Signing}"
gh secret set ANDROID_SIGNING_KEY_PEM --repo rebeccali/lasernotes-public < "$keydir/signing.pem"
gh secret set ANDROID_SIGNING_CERT --repo rebeccali/lasernotes-public < "$keydir/signing.crt"
```

Use the key that signed your installed APKs so Android can update them in place. CI supplies `versionCode = 1000 + GITHUB_RUN_NUMBER`, keeping it above the existing manually published code. Each new run gets a higher number, and reruns keep their original number and tag. Update `versionName` in `android/app/build.gradle` when you want to change the version shown in Android.

### Enable downloads on the mini

Use the [automatic deployment setup](#deploy-automatically-from-github). Install a JDK 17 that macOS recognizes through `/usr/bin/java`. Copy only `build-tools/35.0.0/lib/apksigner.jar` from the Android SDK on the build machine to the mini's LaserNotes data directory as `apksigner.jar`. The mini does not need the Android SDK to verify downloads.

On the build machine, print the certificate's SHA-256 fingerprint from your existing signing directory.

```sh
keydir="${LASER_SIGNING_DIR:-$HOME/Library/Application Support/LaserNotes Signing}"
openssl x509 -in "$keydir/signing.crt" -noout -fingerprint -sha256
```

On the mini, place the 64 hex digits after the equals sign, with the colons removed, in the data directory's `android-signing.sha256`. Use the standard path below or substitute the directory configured by `LASER_DATA`.

```sh
data="$HOME/Library/Application Support/LaserNotes"
printf '%s\n' 'REPLACE_WITH_64_HEX_DIGITS' > "$data/android-signing.sha256"
```

The deploy agent checks GitHub's latest published release at most once every 15 minutes and immediately after a successful code deploy, subject to any GitHub rate-limit backoff. It uses the stored ETag to skip unchanged releases and also skips an APK whose checksum already matches the copy on disk. For a new APK it checks the SHA-256 and uses `apksigner` to verify the APK signature and compare the signer's certificate with the local fingerprint. It then atomically replaces `LaserNotes.apk` in the data directory. A failed check leaves the previous APK in place. The agent writes each new failure to `deploy.log` and logs when checks recover. The signing key stays in Actions and on your signing machine. [Android apksigner reference](https://developer.android.com/tools/apksigner)

### Verify or roll back

Check that the GitHub release includes both assets. Look for `Installed Android APK from GitHub release` and the matching tag in the mini's `deploy.log`. Compare `shasum -a 256 "$data/LaserNotes.apk"` with the value in the release checksum. On your phone, open LaserNotes and tap **Download update**.

To pause APK downloads, rename `android-signing.sha256` to `android-signing.sha256.disabled` and let any active deploy check finish. Restore a known-good signed APK using the temporary file and rename commands in [Android and widget](#android-and-widget). This rolls back the file the server offers. For phones that already installed a newer version, revert the Android code on `main` so Actions can publish the prior behavior with a higher version code. Restore the fingerprint filename once the corrected release is latest.

## Grocery and recipe scaling

Choose **Scale recipe**, then enter a positive multiplier (or pick a preset on iOS or Android) and review the live preview before applying. It applies to all lines in the current note that begin with a quantity after optional indentation, a bullet and a checkbox. For example, doubling `- [ ] ½ cup olive oil` gives `- [ ] 1 cup olive oil`. Integers, decimals, slash fractions, mixed numbers and common fraction glyphs are supported. Results round to three decimal places. Units and wording stay as written. Ranges such as `1–2` and quantities embedded in sentences are left alone.

## Build and check

Run `make` on a Mac with Xcode and its iOS SDK, Python 3.9+, Node.js, JDK 17 and Android SDK platform 36 with Build Tools 35.0.0. Set `ANDROID_HOME` and `JAVA_HOME` for your installation. GitHub Actions builds both mobile clients on each pull request and on main.

| Command | Output |
| --- | --- |
| `make android` | Debug APK under `android/app/build/outputs/apk/debug/` |
| `make ios` | Unsigned app and WidgetKit extension under `build/ios/` |
| `make test` | Server integration tests in temporary vaults, web syntax and conflict checks |
| `make core` | Swift storage, sync and editing tests on macOS |
| `make check` | Generated mobile rules and Xcode project consistency |

Open `LaserNotes.xcodeproj` for iOS 17+ development. The app and widget need the same App Group entitlement. Keep the bundle identifiers, signing profiles and group consistent with your signing environment. Regenerate the project with `python3 tools/genproj.py` after changing Swift filenames. Use the dynamic colors in `Shared/Solarized.swift`.

Native SwiftUI and Android views share the Markdown grammar, fractions, colors and limits generated by `python3 tools/mobile.py` from `mobile/rules.json` and the patterns in the generator. Commit both generated files. When changing behavior, test both clients against the same server.

## Repository and releases

Keep the combined source in one development repository. The iOS signing host maintains a separate deployment history. From the reviewed development commit, run `scripts/prepare-ios-train.sh TOPIC SIGNING_REMOTE` with a fresh topic and the local name of the signing remote. This creates a local `train/TOPIC` branch on the latest deployment main without switching the working tree. It copies only the app, widget, shared Swift code, generated project and generator. Review the printed diff command for independent upstream changes before pushing the branch to that remote. The host checks the app and widget, then handles merging and TestFlight signing when enabled. Never push directly to its main. Keep host-only files, release credentials, local addresses, personal notes, photos and signing material out of the development repository. A fresh clone needs its own configuration.
