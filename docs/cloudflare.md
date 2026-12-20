# Open LaserNotes through Cloudflare Access

For Rebecca's own install values and remaining steps, see [Rebecca's Cloudflare setup](cloudflare-rmli.md).

Use Cloudflare Tunnel and Access to reach LaserNotes at `https://notes.example.com` without connecting each client to Tailscale. Your existing Tailscale address continues to reach the same vaults.

## Prerequisites

- A working LaserNotes installation and a locally managed Cloudflare Tunnel on the same Mac.
- A hostname in a Cloudflare DNS zone you control (this guide uses `notes.example.com`).
- Run all LaserNotes commands from the installed checkout as the account that owns the vault.
- Complete steps 1–3 before publishing the DNS record in step 4.

## 1. Create the Cloudflare Access application

- In **Zero Trust → Integrations → Identity providers**, add **One-time PIN** if it is missing. [Cloudflare one-time PIN setup](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/)
- In **Access controls → Applications**, add a **Self-hosted** application for `notes.example.com` with a blank path and **One-time PIN** enabled.
- Add an **Owners** policy with action **Allow**, select **Emails** under **Include**, and enter the authorized email addresses.
- Save the application, then copy the **Application Audience (AUD) tag** from the Access application's **Additional settings**.
- Find your **team name** in the Cloudflare dashboard under **Zero Trust → Overview** (use the team name itself, without `.cloudflareaccess.com`).

## 2. Create a service token for mobile apps

- In **Access controls → Service credentials → Service Tokens**, create a service token with an expiration. [Cloudflare service token setup](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/)
- Save the client ID and client secret in your password manager right away because Cloudflare shows the secret only once.
- Create separate tokens for each device if you want to revoke devices individually.
- Open the Access application, add a policy with action **Service Auth**, select **Service Token** under **Include**, choose your token, and save.

## 3. Protect the tunnel route

Back up the tunnel configuration, then add this rule under `ingress:` above the final catch-all rule. [Cloudflare tunnel origin parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/origin-parameters/#access)

```yaml
  - hostname: notes.example.com
    service: http://127.0.0.1:<port>
    originRequest:
      access:
        required: true
        teamName: "<team>"
        audTag: ["<application-aud-tag>"]
```

- Replace `notes.example.com` with your chosen hostname.
- Replace `<port>` with the LaserNotes server port (default `8731`, changed with `laser.py serve --port`; the installer's LaunchAgent uses the default unless changed).
- Replace `<team>` with your team name from **Zero Trust → Overview**.
- Replace `<application-aud-tag>` with the AUD tag from the Access application's **Additional settings**.
- The `access` block makes `cloudflared` validate the Cloudflare Access JWT before forwarding requests to LaserNotes.
- Run `cloudflared tunnel ingress validate` against your tunnel configuration and restart `cloudflared` (for a user LaunchAgent named `com.cloudflare.cloudflared`):

```sh
launchctl kickstart -k "gui/$(id -u)/com.cloudflare.cloudflared"
```

## 4. Publish DNS

- In the Cloudflare DNS zone for `example.com`, create a **CNAME** record for `notes` pointing to `<tunnel-id>.cfargotunnel.com`.
- Replace `<tunnel-id>` with your tunnel's ID and leave **Proxy status** set to **Proxied**.

## 5. Allow the HTTPS origin in LaserNotes

Run these commands from the installed checkout as the account that runs LaserNotes:

```sh
python3 server/laser.py add-origin https://notes.example.com
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

- Use a lowercase `https://` hostname with no trailing slash.
- This keeps the Tailscale origin working alongside the Cloudflare origin.
- Restarting LaserNotes clears existing browser sessions.

## 6. Connect your clients

- **Web**: Open `https://notes.example.com`, enter your authorized email and the emailed code, then enter your LaserNotes pairing key and select **Connect**.
- **Android**: Install LaserNotes 1.6 or later over Tailscale or from the signed-in web notebook, then open **Connect** and enter the HTTPS address, your pairing key, and both **Cloudflare Access** fields. [Android build and publishing guide](guide.md#android-and-widget)
- **iOS**: Install a build with Cloudflare Access support, open **Connect**, enter the HTTPS address and pairing key, and enter the client ID and client secret under **Cloudflare Access (optional)**.
- Each user keeps their own LaserNotes pairing key, and switching an already paired app between addresses uses the same pairing key.
- Leave both Cloudflare Access fields blank when connecting to Tailscale.
- If you also need to rotate the pairing key, update it on the current address before switching.
- In-app Android APK updates download over whichever connection is currently configured.

## Verify

- Open `https://notes.example.com` in a private browser window, complete both sign-ins, and open a note.
- Run `curl -si https://notes.example.com/api/notes` without credentials and confirm Cloudflare Access redirects or denies the request before the API responds.
- Disconnect Tailscale on each phone, sync a note edit, and confirm the change appears on the web.
- If Access refuses a mobile app, check the client ID, client secret, token expiration, and Service Auth policy.
- If a mobile app reports the server is unreachable through Cloudflare, check `cloudflared` and the LaserNotes service.
- Reconnect Tailscale and confirm the original Tailscale address still works.

## Security notes

- Cloudflare terminates HTTPS for the tunnel hostname and can see notebook traffic and the pairing key in transit.
- Mobile apps store service tokens in Android Keystore-encrypted storage or the iOS Keychain.
- Revoke a device's service token in Cloudflare Access if the device is lost.
- The LaserNotes login rate limit is shared across clients, and a correct pairing key still works after repeated wrong guesses.

## Roll back

- Reconnect each app to the Tailscale address with both Cloudflare Access fields blank and verify sync.
- Remove the Cloudflare DNS record and the LaserNotes ingress rule, then validate and restart `cloudflared`.
- Keep the Access application active until the route is gone, then delete it and revoke any dedicated service tokens.
- Run `python3 server/laser.py remove-origin https://notes.example.com` and restart the LaserNotes LaunchAgent as in step 5.
