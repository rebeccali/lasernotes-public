# Open LaserNotes through Cloudflare Access

Use Cloudflare Tunnel and Access to reach your notebook at `https://notes.example.com` without connecting the client to Tailscale. Use a hostname in a Cloudflare DNS zone you control. The original Tailscale address continues to reach the same vaults.

These steps assume a working LaserNotes installation and a locally managed Cloudflare Tunnel on the same Mac. Set up Access and tunnel-side token validation before publishing DNS. Run the LaserNotes commands from the installed checkout as the account that owns the vault.

## 1. Configure Cloudflare Access

1. In **Zero Trust → Integrations → Identity providers**, add **One-time PIN** if it is missing. [Cloudflare one-time PIN setup](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/)
2. In **Access controls → Service credentials → Service Tokens**, create a service token with an expiration. Save the client ID and secret in your password manager. Cloudflare displays the secret once. You can create separate tokens for each device so you can revoke them individually. [Cloudflare service token setup](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/)
3. In **Access controls → Applications**, add a **Self-hosted** application. Set the public hostname to `notes.example.com`, leave the path blank to cover the entire host, and enable **One-time PIN** as a login method.
4. Add an **Owners** policy with action **Allow**. Under **Include**, select **Emails** and enter the addresses authorized to sign in.
5. Add a policy with action **Service Auth**. Under **Include**, select **Service Token** and choose the tokens the apps should use. Save the application with both policies.
6. Copy the application's **Application Audience (AUD) tag** from the application overview. Record your team name, which is the `<team>` part of `<team>.cloudflareaccess.com`.

## 2. Protect the tunnel route

Back up the tunnel configuration. Under `ingress:`, add this rule above the final catch-all. Replace the hostname, team name and AUD placeholder. The `access` settings make cloudflared validate the application's Access JWT before it forwards a request to LaserNotes. [Cloudflare tunnel origin parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/origin-parameters/#access)

```yaml
  - hostname: notes.example.com
    service: http://127.0.0.1:8731
    originRequest:
      access:
        required: true
        teamName: "<team>"
        audTag: ["<application-aud-tag>"]
```

Run `cloudflared tunnel ingress validate` against the configuration used by the tunnel and restart its service. The following command restarts a user LaunchAgent named `com.cloudflare.cloudflared`.

```sh
launchctl kickstart -k "gui/$(id -u)/com.cloudflare.cloudflared"
```

## 3. Publish DNS

In the hostname's Cloudflare DNS zone, create a **CNAME** for `notes` pointing to `<tunnel-id>.cfargotunnel.com`. Use your tunnel's ID and leave **Proxy status** set to **Proxied**.

## 4. Allow the HTTPS origin in LaserNotes

Run the following commands from the installed checkout.

```sh
python3 server/laser.py add-origin https://notes.example.com
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

The hostname is added alongside the Tailscale origin. Use a lowercase HTTPS hostname without a trailing slash. Restarting LaserNotes clears browser sessions.

## 5. Connect your clients

- **Web**. Open `https://notes.example.com`, enter your authorized email, then enter the code Cloudflare emails you. At the LaserNotes sign-in screen, enter your LaserNotes pairing key and select **Connect**.
- **Android**. Install LaserNotes 1.6 or later. From **Connect**, enter the HTTPS address, your LaserNotes pairing key, and both **Cloudflare Access** fields. You can install a signed APK over Tailscale or download it from the signed-in web notebook. In-app APK updates use the current connection. [Android build and publishing instructions](../README.md#android-and-widget)
- **iOS**. Install a build with Cloudflare Access support. From **Connect**, enter the HTTPS address and your LaserNotes pairing key. Under **Cloudflare Access (optional)**, enter the client ID and client secret.

Each user continues to use their own LaserNotes pairing key. When switching an already paired app between the two addresses, use the same pairing key. Leave both Access fields blank when connecting to Tailscale. If you need to rotate the pairing key as well, update it at the current address before switching.

## Verify

1. Open the Cloudflare URL in a private browser window. Complete both sign-ins and open a note.
2. Run `curl -si https://notes.example.com/api/notes` without credentials. Expect an Access redirect or denial before the notebook API responds.
3. With Tailscale disconnected on the phone, sync in each mobile app. Confirm that a note edited on the phone appears on the web. If Access refuses the app, check the client ID, secret, token expiration, and Service Auth policy. If the app reports that the server is unreachable through Cloudflare, check the tunnel and LaserNotes service.
4. With Tailscale connected, confirm that the original address still works.

Cloudflare terminates HTTPS for the tunnel hostname and can see the notebook traffic and pairing key in transit. The apps keep service tokens in Android Keystore-encrypted storage or iOS Keychain. Revoke a device's service token if it is lost. The LaserNotes login rate limit is shared across clients, and a correct pairing key still works after repeated wrong guesses.

## Roll back

1. Reconnect each app to the Tailscale address with both Cloudflare fields blank. Verify sync.
2. Remove the Cloudflare DNS record and the LaserNotes ingress rule. Validate and restart cloudflared. Keep the Access application active until the route is gone, then delete it and revoke any service tokens dedicated to it.
3. Run `python3 server/laser.py remove-origin https://notes.example.com` and restart the LaserNotes LaunchAgent using step 4.
