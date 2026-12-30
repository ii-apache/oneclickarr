# Start here
A stack is a group of apps that belong together. One press installs all of them, gives them your login and connects the ones that need each other. You find them in the App store under [Stacks](#/stacks).
## Install a stack

1. Open [Stacks](#/stacks) and press **Install** on the one you want.
2. A window shows what is picked. You can leave everything as it is.
3. Press the button at the bottom. The first time takes a few minutes, because every app is downloaded. You can close the page in the meantime.

Apps you have already are not installed twice. They stay as they are and are connected to the new ones.
## Which one is for what

- **Movies and shows:** you ask for something in Seerr, Sonarr and Radarr look for it, and it shows up in Jellyfin with subtitles. You can pick Plex or Emby in place of Jellyfin.
- **Music:** Navidrome plays your albums, and Lidarr looks for new ones.
- **Books and audiobooks:** Kavita for reading, Audiobookshelf for listening, Bindery to find more.
- **Comics and manga:** Komga is the shelf, and Komf finds covers and descriptions.
- **Photos and files:** Immich for the photos of your phone, Nextcloud for documents.
- **No ads, and safe from anywhere:** AdGuard Home and Unbound for your home, Tailscale for the road.
- **Look after the server:** messages when an app stops or a drive gets old.
## What is left for you

Some things only you can do, because they need an account of yours. When a stack is ready, its card lists them under **Left for you**.

- **Prowlarr** needs at least one site to search. Its [guide](guide:prowlarr) shows how, and all the other apps get it from there.
- **SABnzbd** needs your Usenet provider.
- **Tailscale** needs one sign-in.
- **AdGuard Home** works for the whole house once your [router uses it](guide:adguard).
# More about it
## Usenet, torrents or later

Three stacks ask how you want to download.

- **Usenet** is fast and private, and needs a paid provider. If you have one, type its details in the window. Otherwise [compare providers](#/choose/usenet).
- **Torrents** are free, but others can see your home address. Use a VPN with it. The window asks for its file, and the [guide of Gluetun](guide:vpn) shows where to find it.
- **Decide later** installs the rest. When you add a download app one day, it connects by itself.
## Leave something out

Open **What will be installed** in the window and take the tick away. An app that another one needs keeps its tick. You can add it later with **Add what is missing**.
# When you need help
## If something goes wrong

- **One app did not install.** The others are fine. The message says why. Press **Add what is missing** to try that one again.
- **It takes very long.** The movies stack is almost 2 GB. The bar at the top shows what is being downloaded.
- **You have one of the apps from before.** OneClickarr does not install it a second time by itself. [Bring it in](#/bring) first, then add the rest.
