# Share a note

Each person pairs with an invite for their own account. Share an individual note from its editor.

1. Open an active note while connected. Choose **Options → Share note** on iPhone or Android. In the web editor, open **Note tools**.
2. Pick a person from the server directory. On the web, check their name and select **Save**.
3. The note appears in their notebook on the next sync. Both people can edit the same note and its current cover. Older photos stay private to the owner.

Return to the same menu to stop sharing. On the web, uncheck the name and save. Only the note owner can change access, archive or trash a note. Archiving or trashing removes access, including after a restore. The server blocks further access immediately after revocation. Offline devices remove the note from the notebook on their next sync. Previously downloaded content or copies may remain on a device.

The owner's vault holds the only Markdown file. Sharing a plain Markdown file for the first time adds LaserNotes metadata to keep its ID stable. If both people change the body, the last successful save wins for the whole body, including checkboxes.

## Manage users in the browser

1. Sign in to the web notebook as the server owner. Select your name in the top right, then **Manage users**.
2. Enter a display name, check the suggested user ID and select **Create user**. The ID is permanent.
3. Select **Invite link** beside the new user. Send the link privately or have them scan the QR code. The link works once and expires after 24 hours. They need access to the server.

The new user can connect right away. They start with an empty notebook. Everyone can see the names and IDs in the sharing directory. Use **Rename** to change a display name without affecting notes or sharing.

Use **Regenerate key** if someone loses a device or their credentials are exposed. It signs out every device on that account and cancels its invite. If you regenerate your own key, select **Sign back in** before leaving the dialog. Then [create new invites](guide.md#adding-a-person-or-a-new-device) for the devices that need to reconnect.

Mobile installations stay bound to one account to keep offline notes separate. In a browser, sign out before switching accounts.

## Command-line alternative

The original notebook keeps the account ID `owner`. Run these commands from the project folder on the server. Save the key printed once by `add-user`. The restart command assumes the macOS installer.

```sh
python3 server/laser.py set-name --user owner --name "Alex"
python3 server/laser.py add-user --user sam --name "Sam"
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

By default the new vault lives in the server data directory under `users/sam/vault/`. To use a separate Obsidian vault instead, pass `--vault "/path/to/Other Vault"` to `add-user`. Its `LaserNotes/` folder must be empty or absent. The server operator can read the files in both vaults.

The backup agent keeps separate local Git histories. Only the original account uses its existing backup remote. To configure a different private remote for the second user, run `python3 scripts/backup.py --user sam --github git@github.com:YOUR-ACCOUNT/SECOND-PRIVATE-REPO.git`. Back up the server data directory separately for photos, sharing permissions and configuration.

To replace a lost key, run `python3 server/laser.py rotate-key --user sam` and restart the service. Only that account needs the replacement key. Restarting ends all browser sessions.
