# Rebecca's Cloudflare setup

Personal values and run order for Rebecca's LaserNotes install; see the [generic Cloudflare Access guide](cloudflare.md) for full details and rollback steps.

## Install values

- **Hostname**: `notes.twolinescrossing.art` (`https://notes.twolinescrossing.art`).
- **Server port**: `8731` (`http://127.0.0.1:8731`).
- **Server account**: `rmli`.
- **Server checkout**: `~/rmli-projects/lasernotes-ios`.
- **Server restart**: `launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"`.
- **Team name**: see **Zero Trust → Overview** in the Cloudflare dashboard.
- **AUD tag**: see the Access application's **Additional settings**.
- **Tunnel ID, service token client ID and secret, LaserNotes pairing key, and Tailscale address**: from your password manager.

## Already done

- Steps 1–4 of the [generic guide](cloudflare.md) (Access app, service token, tunnel ingress, and DNS) are already done.

## Next steps

Run these steps in order after the Cloudflare Access branch merges to `main`.

### 1. Update the server checkout

As the `rmli` account, update the checkout:

```sh
cd ~/rmli-projects/lasernotes-ios
git stash
git pull --ff-only
```

### 2. Allow the Cloudflare origin and restart

From `~/rmli-projects/lasernotes-ios` as `rmli`, add the origin and restart the LaunchAgent:

```sh
python3 server/laser.py add-origin https://notes.twolinescrossing.art
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

- Restarting LaserNotes clears existing browser sessions.

### 3. Sign in on the web

- Open `https://notes.twolinescrossing.art` in a browser.
- Enter your authorized email and the one-time PIN from Cloudflare.
- Enter your LaserNotes pairing key from your password manager and select **Connect**.

### 4. Set up Android 1.6

- Install LaserNotes 1.6 or later from the signed-in web notebook or over Tailscale.
- Open **Connect** and enter `https://notes.twolinescrossing.art`.
- Enter your LaserNotes pairing key and the Cloudflare Access client ID and secret from your password manager.

### 5. Set up iOS

- Install an iOS build with Cloudflare Access support.
- Open **Connect** and enter `https://notes.twolinescrossing.art` and your LaserNotes pairing key from your password manager.
- Under **Cloudflare Access (optional)**, enter the client ID and secret from your password manager.

### 6. Verify

- Run `curl -si https://notes.twolinescrossing.art/api/notes` without credentials and confirm Cloudflare Access redirects or denies the request.
- Turn off Tailscale on both phones and confirm a note edit syncs to the web.
- Turn Tailscale back on and confirm the existing Tailscale address from your password manager still works.
