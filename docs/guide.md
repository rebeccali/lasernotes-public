# LaserNotes guide

[Set up your iPhone](../README.md) · [Server setup](#set-up-the-server) · [Add a person or device](#adding-a-person-or-a-new-device) · [Development](#build-and-check)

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

3. Open the HTTPS address in your browser and enter the pairing key. Use the Users page to invite other people or pair your phone.

The installer starts two user LaunchAgents. The server listens on 127.0.0.1:8731. The backup job snapshots Markdown every five minutes. Both run while the server account is logged in. Keep the vault available locally and the server awake when you need remote access. For startup errors, check `~/Library/Application Support/LaserNotes/server.log` or `backup.log`. Run the installer again after moving the project or changing Python installations.

## Adding a person or a new device

1. The owner signs in to the web notebook and selects their name → [Manage users](sharing.md#manage-users-in-the-browser). For a new person, create a user first. To pair another device for an existing account, use that account’s row, including the owner’s own row.
2. Select **Invite link**. Send it privately using **Copy link** or **Share**, or have the person scan the QR code on their phone. The link works once and expires after 24 hours. Creating another link for that user cancels the previous one.
3. The person opens the link on the device they want to use. Select **Use in this browser** to sign in here, or **Open in the LaserNotes app** if the iPhone or Android app is installed. Follow the [installation steps](../README.md#iphone) first if needed. If the app asks for Cloudflare Access credentials, enter the service-token client ID and secret in the connection form. Ask the server owner for those credentials.

If your app only accepts a server address and key, select **Show a key for an older app** and copy both values into the app’s **Connect** form.

For an expired or already used link, ask the owner to create a new one. Each additional browser or app needs its own invite. Pairing a new device keeps the other devices signed in.

**Regenerate key** in the Users page signs out every device for the selected user and cancels that user’s outstanding invite. To pair again, the owner creates fresh invites. When regenerating the owner’s key, use **Sign back in** in the same browser to regain access to the Users page.

## Pairing key

Server setup prints an initial owner key once. Save it in your password manager to sign in before you can create invites. Existing devices can still use their pairing keys. The server stores only hashes of keys and invites.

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

Open your invite link and select **Open in the LaserNotes app**. Connecting uploads local notes and photos. The key stays in the device Keychain. Pull down or tap the sync status to retry. Edits save locally before sync. The system schedules background refresh opportunistically and locked devices may defer sync until unlock. Add the small, medium or large widget from the iOS widget gallery. The widget opens pinned and recent notes, creates notes and lists, and can toggle tasks offline. Widget edits sync on the next app refresh.

## Android and widget

Install a signed **LaserNotes.apk** on Android 9 or newer. The release is non-debuggable. To rebuild it, use JDK 17, Android SDK platform 36 and Build Tools 35.0.0:

```sh
(cd android && ./gradlew assembleRelease)
scripts/sign-android.sh
```

The personal release key and certificate are stored on your signing Mac in `~/Library/Application Support/LaserNotes Signing/`, outside Git. Back up this directory securely. Android requires the same signing identity for updates. On a fresh signing machine, restore this directory before signing an update. Use `scripts/sign-android.sh --init` only when creating a new signing identity. For development, `./gradlew assembleDebug` in the Android project builds an APK with a separate development signature.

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

Automatic Android releases split the work across three roles:

- **The signing machine** (whichever computer currently holds your existing Android signing identity in `~/Library/Application Support/LaserNotes Signing/`): keeps the personal release private key (`signing.pem`) and public certificate (`signing.crt`) used to sign earlier APKs. You only need it during initial setup to upload the signing secrets to GitHub and read the public certificate's fingerprint.
- **GitHub Actions** (**Release Android APK** workflow): runs on every push to `main`, builds the release APK, signs it in a temporary directory using the repository's Actions secrets, and publishes `LaserNotes.apk` and its checksum file `LaserNotes.apk.sha256` on a public GitHub release tagged `android-<versionCode>-<short SHA>`.
- **The build server** (the Mac running LaserNotes with [automatic deployment](#deploy-automatically-from-github)): fetches the latest published APK from GitHub, verifies its checksum and signing certificate against your trusted fingerprint, installs it into the LaserNotes data directory, and serves it to LaserNotes users.

The published APK is public on GitHub and contains no secrets; users pair at runtime with an invite link (or a pairing key on an older build, plus a Cloudflare service token if used). Releases accumulate, one per merge to `main`. To remove an old release, open it on the repository's **Releases** page and select **Delete**.

Unless a step specifically says it runs on the signing machine (to read existing signing files) or on GitHub, run all server-side setup, verification, and rollback commands on the **build server** as the account that runs LaserNotes.

### Set the signing secrets

Android only installs an update over an existing app if the new APK is signed with the same release identity. Uploading `signing.pem` and `signing.crt` as GitHub Actions secrets lets GitHub Actions sign new releases with that existing identity without checking keys into Git.

Run these commands on the signing machine that already holds your `LaserNotes Signing` directory, after authenticating the GitHub CLI (`gh auth login`) as a repository administrator:

```sh
keydir="${LASER_SIGNING_DIR:-$HOME/Library/Application Support/LaserNotes Signing}"
gh secret set ANDROID_SIGNING_KEY_PEM --repo rebeccali/lasernotes-public < "$keydir/signing.pem"
gh secret set ANDROID_SIGNING_CERT --repo rebeccali/lasernotes-public < "$keydir/signing.crt"
```

You can run these upload commands on the build server only if the build server itself already holds your `LaserNotes Signing` directory. Do not copy `signing.pem` onto the build server just to enable APK downloads—the build server does not need the private key to verify or serve releases.

**Missing secrets:** Before building, the **Release Android APK** workflow checks whether both `ANDROID_SIGNING_KEY_PEM` and `ANDROID_SIGNING_CERT` are set. If either secret is missing or empty, the workflow does not fail; it posts the notice `Android signing secrets are missing; skipping APK release.` and skips building, signing, and publishing. To confirm both secrets are present, run `gh secret list --repo rebeccali/lasernotes-public` or check **Settings → Secrets and variables → Actions** on GitHub.

**Version codes:** CI sets `versionCode = 1000 + GITHUB_RUN_NUMBER`, keeping automatic releases above the default local value (`7`) so Android treats each published APK as an upgrade. Each new workflow run gets a higher number, and reruns keep their original number and tag. Update `versionName` in `android/app/build.gradle` when you want to change the version shown in Android.

### Enable fetching and serving GitHub-built APKs on the build server

This setup lets the build server automatically fetch GitHub-built APKs, verify them locally, and serve them to LaserNotes users (via **Install on Android → Download Android APK** in the web notebook and **Download update** in the Android app).

First, enable [automatic deployment](#deploy-automatically-from-github) on the build server so its deploy agent runs `scripts/deploy.py`. Download verification on the build server uses only public verification materials—never the private key (`signing.pem`), which stays in GitHub Actions secrets and on your signing machine.

Set up three pieces on the build server (using `~/Library/Application Support/LaserNotes`, or the directory configured by `LASER_DATA`):

1. **JDK 17 (at `/usr/bin/java`)**
   - **Why:** `apksigner.jar` is a Java tool, and `scripts/deploy.py` invokes `/usr/bin/java` directly to verify each downloaded APK.
   - **Where it goes:** Install a JDK 17 on the build server that macOS recognizes through `/usr/bin/java` (registered under `/Library/Java/JavaVirtualMachines/`).
   - **Check:** On the build server, run `/usr/bin/java -version` and confirm it reports Java 17 instead of `Unable to locate a Java Runtime`.

2. **`apksigner.jar`**
   - **Why:** Verifies the APK's cryptographic signature and prints its signer certificate's SHA-256 digest so the build server can reject corrupted, unsigned, or wrongly signed files without installing the full Android SDK.
   - **Where it goes:** Copy only `build-tools/35.0.0/lib/apksigner.jar` from a machine with Android SDK Build Tools 35.0.0 into the build server's LaserNotes data directory as `apksigner.jar`. The build server does not need the rest of the Android SDK.
   - **Check:** On the build server, confirm Java can run the verifier JAR:

     ```sh
     data="${LASER_DATA:-$HOME/Library/Application Support/LaserNotes}"
     /usr/bin/java -jar "$data/apksigner.jar" version
     ```

3. **Trusted certificate fingerprint (`android-signing.sha256`)**
   - **Why:** Pins the exact public signing certificate the build server accepts. This file also acts as the on/off switch for APK polling: until `android-signing.sha256` exists, the deploy agent skips GitHub release checks completely. It contains only a hash of your public certificate, not the private key.
   - **Where it comes from:** On the signing machine holding `signing.crt`, print the certificate's SHA-256 fingerprint:

     ```sh
     keydir="${LASER_SIGNING_DIR:-$HOME/Library/Application Support/LaserNotes Signing}"
     openssl x509 -in "$keydir/signing.crt" -noout -fingerprint -sha256
     ```

   - **Where it goes:** On the build server, write only the 64 hex digits after the equals sign, with all colons removed, into `android-signing.sha256` in the LaserNotes data directory:

     ```sh
     data="${LASER_DATA:-$HOME/Library/Application Support/LaserNotes}"
     printf '%s\n' 'REPLACE_WITH_64_HEX_DIGITS' > "$data/android-signing.sha256"
     ```

   - **Check:** On the build server, verify the file contains exactly 64 hex characters:

     ```sh
     grep -Eq '^[0-9a-fA-F]{64}$' "$data/android-signing.sha256" && echo ok
     ```

     If a signed `LaserNotes.apk` is already present in `$data`, you can also run `/usr/bin/java -jar "$data/apksigner.jar" verify --print-certs "$data/LaserNotes.apk"` on the build server and confirm its `Signer #1 certificate SHA-256 digest` matches `android-signing.sha256`.

Once `android-signing.sha256` is in place, the build server's deploy agent checks GitHub's latest published release at most once every 15 minutes and immediately after a successful code deploy, subject to any GitHub rate-limit backoff. It stores the ETag and check state in `android-release.json` to skip unchanged releases and skips downloading an APK whose checksum already matches `$data/LaserNotes.apk`. For a new APK, it verifies the SHA-256 against `LaserNotes.apk.sha256`, runs `apksigner.jar` to confirm the signature is valid and matches only your pinned certificate fingerprint, and atomically replaces `$data/LaserNotes.apk`. A failed check leaves the previous APK in place. The agent writes each new failure once to `deploy.log` and logs `Android APK update recovered` when checks succeed again. [Android apksigner reference](https://developer.android.com/tools/apksigner)

### First-run verification and rollback

Adding the signing secrets does not publish a release retroactively—the first GitHub-built APK is created on the next push or merge to `main`. Verify the full pipeline once that run completes:

1. **Check the workflow run on GitHub:** Open **Actions → Release Android APK** and confirm the run succeeded without the `Android signing secrets are missing; skipping APK release.` notice.
2. **Check the GitHub release assets:** Open the new `android-<versionCode>-<short SHA>` release on the repository's **Releases** page and confirm both `LaserNotes.apk` and `LaserNotes.apk.sha256` are attached.
3. **Check `deploy.log` on the build server:** Because GitHub Actions takes a few minutes to build and sign the APK after a merge, wait for the workflow to finish and for the build server's next release check (up to 15 minutes). Look for `Installed Android APK from GitHub release` and the matching tag in `~/Library/Application Support/LaserNotes/deploy.log` (or `$LASER_DATA/deploy.log`). If you created `android-signing.sha256` before any release existed, `deploy.log` may show one initial `Android APK update failed:` (HTTP 404) line followed by `Android APK update recovered` once the first release installs.
4. **Compare the checksum on the build server:** Run `shasum -a 256 "${LASER_DATA:-$HOME/Library/Application Support/LaserNotes}/LaserNotes.apk"` and confirm it matches the hash in the release's `LaserNotes.apk.sha256`.
5. **Install from your phone:** Open LaserNotes on Android and tap **Download update** (or select your name → **Install on Android → Download Android APK** in the web notebook) to confirm the build server serves the APK and Android installs it in place.

To pause automatic APK fetching on the build server, rename `android-signing.sha256` to `android-signing.sha256.disabled` in the LaserNotes data directory and let any active deploy check finish. To roll back the file the server offers, restore a known-good signed APK using the temporary file and rename commands in [Android and widget](#android-and-widget). For phones that already installed a newer version, revert the Android code on `main` so Actions can publish the prior behavior with a higher version code, then restore `android-signing.sha256` once the corrected release is latest.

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
