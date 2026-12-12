# LaserNotes

Write notes and checklists offline and sync them with your own Markdown notebook.

## Set up your iPhone

If your server is already running, you only need to install LaserNotes on your iPhone (iOS 17 or later).

1. Install [TestFlight](https://apps.apple.com/app/testflight/id899247664), accept your LaserNotes invitation and tap **Install**.
2. Connect your iPhone to the server’s **Tailscale** network.
3. Open **LaserNotes** and tap **Connect**.
4. Enter your server address (for example, `https://notebook.example:8443`) and **pairing key**. Tap **Connect** again.

When you see **Synced**, you’re ready. Connecting also uploads any notes and photos already saved in LaserNotes on this phone.

**Missing the address or key?** Check your password manager or ask whoever set up the server. [Pairing key help](docs/guide.md#pairing-key)

## Other platforms and setup

The same notebook works on [Android](docs/guide.md#android-and-widget) and in a browser. See how to [add users and share notes](docs/sharing.md). For a new notebook, see [server setup](docs/guide.md#set-up-the-server). For source builds, see [development instructions](docs/guide.md#build-and-check).
