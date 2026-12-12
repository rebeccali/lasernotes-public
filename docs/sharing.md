# Share a note

Each person pairs with the same server address and **their own pairing key**. A key opens that person’s whole notebook. Never give someone your key to share a note.

1. Open an active note while connected. Choose **Options → Share note** on iPhone or Android. In the web editor, open **Note tools**.
2. Pick a person from the server directory. On the web, check their name and select **Save**.
3. The note appears in their notebook on the next sync. Both people can edit the same note and its current cover. Older photos stay private to the owner.

Return to the same menu to stop sharing. On the web, uncheck the name and save. Only the note owner can change access, archive or trash a note. Archiving or trashing removes access, including after a restore. The server blocks further access immediately after revocation. Offline devices remove the note from the notebook on their next sync. Previously downloaded content or copies may remain on a device.

The owner's vault holds the only Markdown file. Sharing a plain Markdown file for the first time adds LaserNotes metadata to keep its ID stable. If both people change the body, the last successful save wins for the whole body, including checkboxes.

## Manage users in the browser

1. Open the web notebook with the original server owner's pairing key. Select your name in the top right, then **Manage users**.
2. Enter a display name, check the suggested user ID and select **Create user**. The ID is permanent.
3. Save the new key before closing the dialog. Send the new user the server address and **their own key** privately. They need access to the server on the private network.

The new user can connect right away. They start with an empty notebook. Everyone can see the names and IDs in the sharing directory. Use **Rename** to change a display name without affecting notes or sharing.

Use **Regenerate key** if a key is lost. The old key immediately stops working for that person and their browser sessions end. Pair their devices again with the new key. If you replace your own key, save it before leaving the dialog so you can sign back in. Anyone paired as the server owner can issue new keys for any account, so keep the owner key private.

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
