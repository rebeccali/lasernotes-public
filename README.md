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

To connect a device, get the server’s HTTPS address and your own pairing key from the server owner. [Pairing key help](docs/guide.md#pairing-key)

If your server uses Tailscale, install it on each device you’ll use and sign in with an account that can access the server. [Download Tailscale](https://tailscale.com/download)

To reach the same notebook through Cloudflare Tunnel and Access, follow the [Cloudflare Access setup guide](docs/cloudflare.md).

## iPhone

Requires iOS 17 or later. If your server uses Tailscale, keep Tailscale connected on your iPhone while pairing or syncing.

1. Install [TestFlight](https://apps.apple.com/app/testflight/id899247664), accept your LaserNotes invitation and tap **Install**.
2. Open **LaserNotes** and tap **Connect**.
3. Enter the server address and your pairing key, then tap **Connect** again.

When you see **Synced**, you’re ready. Connecting also uploads notes and photos you’ve already saved in the app. For automatic Tailscale connections, use [VPN On Demand](https://tailscale.com/docs/features/client/ios-vpn-on-demand?tab=ios).

## Android

Requires Android 9 or later. If your server uses Tailscale, keep Tailscale connected on your Android phone while downloading the APK, pairing, or syncing.

1. On your phone, open the [web notebook](#web), select your name, and choose **Install on Android → Download Android APK**.
2. Open the downloaded APK and follow Android’s install prompts.
3. Open **LaserNotes**, tap **Connect**, and enter the server address and your pairing key.

If the download is unavailable, ask the server owner to publish a signed APK. [Android build and publishing guide](docs/guide.md#android-and-widget) · [Release APKs from GitHub Actions](docs/guide.md#release-apks-from-github-actions)

## Web

If your server uses Tailscale, connect to its private network on the device you’re browsing from. Open the server’s HTTPS address, enter your pairing key, and select **Connect**.

## Server

To host your own notebook on macOS, you’ll need Python 3.9 or later, Git, Tailscale, and a Markdown vault. Follow the setup guide to run the included installer and save the owner pairing key. [Server setup guide](docs/guide.md#set-up-the-server)

[Manage users and share notes](docs/sharing.md) · [Build from source](docs/guide.md#build-and-check)
