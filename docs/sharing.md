# Share a note

Each person pairs with the same server address and **their own pairing key**. A key opens that person’s whole notebook. Never give someone your key to share a note.

1. Open an active note while connected. Choose **Options → Share note** on iPhone or Android. In the web editor, open **Note tools**.
2. Pick a person from the server directory. On the web, check their name and select **Save**.
3. The note appears in their notebook on the next sync. Both people can edit the same note and its current cover. Older photos stay private to the owner.

Return to the same menu to stop sharing. On the web, uncheck the name and save. Only the note owner can change access, archive or trash a note. Archiving or trashing removes access, including after a restore. The server blocks further access immediately after revocation. Offline devices remove the note from the notebook on their next sync. Previously downloaded content or copies may remain on a device.

The owner's vault holds the only Markdown file. Sharing a plain Markdown file for the first time adds LaserNotes metadata to keep its ID stable. If both people change the body, the last successful save wins for the whole body, including checkboxes.

## Add a second account

The existing notebook keeps its key and vault under the account ID `owner`. Run these commands **on the server** from the updated checkout. Replace the example names and user ID. The restart command assumes the macOS installer.

```sh
python3 server/laser.py set-name --user owner --name "Alex"
python3 server/laser.py add-user --user sam --name "Sam"
launchctl kickstart -k "gui/$(id -u)/dev.lasernotes.server"
```

Save the new key shown once by `add-user` and give it privately to the new user. Give their device access to the server’s HTTPS address on the private network. Pair on their own device with the updated app. Mobile installations stay bound to one account to keep offline notes separate. In a browser, sign out before switching accounts. All paired users can see the directory of account IDs and display names.

By default the new vault lives in the server data directory under `users/sam/vault/`. To use a separate Obsidian vault instead, pass `--vault "/path/to/Other Vault"` to `add-user`. Its `LaserNotes/` folder must be empty or absent. The server operator can read the files in both vaults.

The backup agent keeps separate local Git histories. Only the original account uses its existing backup remote. To configure a different private remote for the second user, run `python3 scripts/backup.py --user sam --github git@github.com:YOUR-ACCOUNT/SECOND-PRIVATE-REPO.git`. Back up the server data directory separately for photos, sharing permissions and configuration.

To replace a lost key, run `python3 server/laser.py rotate-key --user sam` and restart the service. Only that account needs the replacement key. Restarting ends all browser sessions.
