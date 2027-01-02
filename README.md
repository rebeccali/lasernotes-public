# LaserNotes

LaserNotes is a self-hosted Google Keep replacement for Android, iPhone, and the web. Write notes and checklists, share individual notes, and sync everything to your own Markdown vault. The Android and iPhone apps also work offline.

## Architecture

- **iPhone** uses Swift and SwiftUI, with a WidgetKit home screen widget. [iOS source](LaserNotes/)
- **Android** uses Java and native Android views, with a home screen widget. [Android source](android/)
- **Web** uses plain HTML, CSS, and JavaScript served directly by the backend. [Web source](web/)
- **Server** uses Python’s standard library. It provides one JSON API for all three clients and stores notes as Markdown files in local vaults. It listens on localhost, and the self-hosted setup uses Tailscale Serve to provide HTTPS access over a private network. [Server source](server/)

<p align="center">
  <a href="docs/screenshots/web.png"><img src="docs/screenshots/web.png" width="74%" alt="LaserNotes in a browser with notes and checklists arranged in four columns"></a>
  <a href="docs/screenshots/iphone.png"><img src="docs/screenshots/iphone.png" width="23%" alt="The same notebook in the iPhone app with pinned notes first"></a>
</p>

To connect a device, ask the server owner for an invite link. Open the link or scan its QR code, then choose your browser or the LaserNotes app. Each link works once and expires after 24 hours. [Adding a person or a new device](docs/guide.md#adding-a-person-or-a-new-device)

If your server uses Tailscale, install it on each device you’ll use and sign in with an account that can access the server. [Download Tailscale](https://tailscale.com/download)

To reach the same notebook through Cloudflare Tunnel and Access, follow the [Cloudflare Access setup guide](docs/cloudflare.md).

## iPhone

Requires iOS 17 or later. If your server uses Tailscale, keep Tailscale connected on your iPhone while pairing or syncing.

1. Install [TestFlight](https://apps.apple.com/app/testflight/id899247664), accept your LaserNotes invitation and tap **Install**.
2. Open your LaserNotes pairing invite on the iPhone and tap **Open in the LaserNotes app**. On an older app build, choose **Show a key for an older app** (or use an existing pairing key) and enter the server address and key in **Connect**.

When you see **Synced**, you’re ready. Connecting also uploads notes and photos you’ve already saved in the app. For automatic Tailscale connections, use [VPN On Demand](https://tailscale.com/docs/features/client/ios-vpn-on-demand?tab=ios).

## Android

Requires Android 9 or later. If your server uses Tailscale, keep Tailscale connected on your Android phone while downloading the APK, pairing, or syncing.

1. Ask the owner for the signed Android APK. If you’re already signed in to the [web notebook](#web), select your name and choose **Install on Android → Download Android APK**.
2. Open the downloaded APK and follow Android’s install prompts.
3. Open your LaserNotes pairing invite on the phone and tap **Open in the LaserNotes app**. On an older app build, choose **Show a key for an older app** (or use an existing pairing key) and enter the server address and key in **Connect**.

If the download is unavailable, ask the server owner to publish a signed APK. [Android build and publishing guide](docs/guide.md#android-and-widget) · [Release APKs from GitHub Actions](docs/guide.md#release-apks-from-github-actions)

## Web

If your server uses Tailscale, connect to its private network on the device you’re browsing from. Open your LaserNotes pairing invite and select **Use in this browser**.

## Server

To host your own notebook on macOS, you’ll need Python 3.9 or later, Git, Tailscale, and a Markdown vault. Follow the setup guide to run the included installer and save the owner pairing key. [Server setup guide](docs/guide.md#set-up-the-server)

[Manage users and share notes](docs/sharing.md) · [Build from source](docs/guide.md#build-and-check)
