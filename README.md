# OneClickarr

Set up your own media server by clicking. OneClickarr runs in your browser. You pick apps from an App store, and it downloads them, sets them up and connects the ones that need each other, such as SABnzbd with Sonarr.

![The Status page](docs/status.png)

## Install

Pick your computer. It takes about five minutes, and Docker is added when it is missing.

| Your computer | What to do |
| --- | --- |
| **Linux, Raspberry Pi** | Paste [one line](#linux-and-raspberry-pi) into a terminal |
| **Windows 10 and 11** | Download [**OneClickarr.cmd**](https://github.com/ii-apache/oneclickarr/releases/latest/download/OneClickarr.cmd) and double-click it ([what you see](#windows-10-and-11)) |
| **Mac** | Paste [one line](#mac) into Terminal |
| **NAS** | Paste [a few lines](#nas) into its Docker app |

At the end you get an address and a setup code. Open the address in a browser and enter the code. Two short pages later you are in the App store. Start with Jellyfin.

### Linux and Raspberry Pi

```
curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash
```

If it says that `curl` was not found, write `wget -qO-` instead of `curl -fsSL`.

**Is something running on this computer already?** The installer is careful by itself. It looks around first and stops when something does not fit. It remembers how your containers, their pages, the network, the drives and the services are doing, and compares all of it after the installation. If something of yours stopped working, OneClickarr goes away again by itself and tells you. Your apps, folders and settings stay as they are, and the first page offers to use the folders you already have.

Do you want to look first whether it fits on your computer? This line changes nothing:

```
curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash -s -- --check
```

If port 8484 is in use, put another one at the end of the first line: `| sudo bash -s -- --port 8585`

### Windows 10 and 11

1. Download [OneClickarr.cmd](https://github.com/ii-apache/oneclickarr/releases/latest/download/OneClickarr.cmd) and double-click it.
2. Windows may say that it protected your PC, because it does not know the file yet. Press **More info**, then **Run anyway**.
3. If Linux for Windows (WSL) is missing, it is added, and the computer may have to restart once. The installation goes on by itself after that.

### Mac

Open **Terminal** (press Command and the space bar, and type `Terminal`), paste this line and press Enter. It never asks for your password.

```
curl -fsSL https://github.com/ii-apache/oneclickarr/releases/latest/download/OneClickarr.command -o ~/Downloads/OneClickarr.command && bash ~/Downloads/OneClickarr.command
```

### NAS

1. Install Docker from the app center of your NAS. It can be called Docker, Container Manager or Container Station.
2. Make a new project there: on UGREEN under **Docker, Project, Create**, on Synology under **Container Manager, Project, Create**, on Unraid under **Compose Manager, Add New Stack**, on TrueNAS under **Apps, Discover, Install via YAML**.
3. Call it `oneclickarr-setup`, paste all the lines of [this file](nas/docker-compose.yml) and start it.
4. Open the log of `oneclickarr-setup`. It shows the address and your setup code.

### By hand

Download [oneclickarr.tar.gz](https://github.com/ii-apache/oneclickarr/releases/latest/download/oneclickarr.tar.gz), unpack it, and run `sudo ./install.sh` in its folder. Next to `OneClickarr.cmd` or `OneClickarr.command`, the same file is used instead of a download.

## What you need

- A computer that can stay on. An old laptop, a small PC, a NAS or a Raspberry Pi 4 or 5 will do.
- 4 GB of memory for a few apps, 8 GB for many.
- An internet connection.

A Docker you have already is used and left as it is. What is different on each system is in the guide [Your computer](catalog/systems.md).

| System | Tried from start to end |
| --- | --- |
| Ubuntu 24.04, Linux Mint 22, Debian 12 and 13, Fedora 45 (also with SELinux), Arch | Yes |
| openSUSE, Raspberry Pi 4 and 5 (64-bit) | Not tried yet |
| Windows 10 and 11, Mac with Apple or Intel chip | Not tried yet |
| UGREEN (UGOS Pro), Synology, QNAP, Unraid, TrueNAS, OpenMediaVault | Not tried yet |

"Not tried yet" means that it was only tried in a copy of that system on another computer. If something does not work, please [open an issue](https://github.com/ii-apache/oneclickarr/issues/new/choose).

## What it does

![The App store](docs/store.png)

- **App store** with 50 apps for movies, shows, music, books, audiobooks, comics, requests, downloads, photos, documents, files, ad blocking, a smart home and looking after the server. Stacks install everything for one purpose with one press. Nothing is installed until you choose it.
- **One login** for all your apps. OneClickarr makes the accounts, so there are no default passwords left, and the Open button signs you in. If you like, Authelia comes along for real single sign on.
- **Any app that runs in Docker**: paste its name, its link or its setup text, and it works like the ones from the App store.
- **Certificates made by your own server**, so apps such as Vaultwarden open with a lock and nobody has to buy a domain.
- **One search for everything**: press `/` or Ctrl K and type what you want, such as "torrent", "quiet hours" or "restart sonarr". It finds apps, settings, guides, plugins and things to do.
- **Status page** that shows whether everything runs and what still needs you. Monitoring apps such as Scrutiny and Uptime Kuma show their results there too. It is live: numbers, downloads and stopped apps change by themselves, without reloading the page. It is made of widgets: move them, change their size, give them a name and a color, or take them away. A bell shows the messages of every app.
- **Files page** with a file explorer for your media and for every other drive, USB stick and NAS on the computer. Upload, move and rename, and what you delete stays in the trash for 30 days. The folders your apps used before show up by themselves, and you can change the place of movies, shows, music and the rest one by one.
- **NAS, RAID and extra disks**: OneClickarr finds a NAS on your network and connects it. Pick what you want to keep there, and it takes along what you have.
- **Containers you already had** are found and taken in by themselves: nothing is moved or restarted, and their plugins and accounts show up too. Nothing is written into them until you say yes. The App store tells you about the ones that are still waiting.
- **One login for the apps you had**: your account in each of them can get your OneClickarr name, e-mail address and password. It stays the same account, no second one is made, and the old login comes back when something does not work.
- **Disks**: make a RAID or wipe disks after a clear warning and with your password, and see how every disk is doing. A RAID you have already is only opened, never changed.
- **Encrypted DNS** for your whole home, with one button.
- **What you already have is used**: your own Gluetun, backups with restic, Borg and others, a UPS with NUT or apcupsd, Watchtower, the topics of your ntfy, the servers in your AdGuard Home, and the names in Nginx Proxy Manager, Traefik or Caddy. OneClickarr finds them, works with them and changes nothing about them. Each has a switch.
- **It grows with your apps**: it starts small, and every app adds something. Sonarr brings the widget Coming up, Seerr the requests with Yes and No, Nginx Proxy Manager names with a lock, Uptime Kuma the watch over your apps.
- **Backups** every night to a USB disk, a NAS, an online provider or another server, locked with your own key. Get back one file, one app, or the whole server on a new computer. Once a month OneClickarr tests whether the backup really works.
- **Accounts**: add a person once, and they get their own login in every app you pick. Make somebody an admin to share the work. The owner always stays the owner.
- **A page for your family**: what works, their apps, how to set up a phone or TV, and a button to say that something is broken.
- **Messages on your phone** through ntfy, Discord or e-mail when something needs you, with quiet hours and a weekly report. OneClickarr looks several times before it says that something is wrong.
- **Fix it**: one button that finds out why an app does not work and repairs it, from a wrong right on a folder to a damaged database. It keeps a copy first.
- **History with undo**, and a trash that keeps deleted apps for 30 days.
- **Anime in a folder of its own**: new anime goes to the anime folder and every other show to TV shows, whether it was added in Sonarr or in Seerr. What you put back yourself stays there.
- **Download to a fast drive first**: downloading and unpacking happen on an SSD, and only finished files go to the NAS or the large disk. A setup that does this already is recognized and left as it is.
- **Downloads that behave**: slower while somebody watches or during the day, and paused before a disk is full.
- **What takes up space**: the largest titles, what nobody watched for a year, and what is there twice.
- **Easy addresses** such as jellyfin.home, and several computers on one page.
- **Look only**: a mode that shows everything and changes nothing, for the first days on a server that is in use. It is on by itself when containers run there already, and comes back when one of them stops in the first hour after you switch it off. Switching it asks for your password.
- **UPS**: connect one, and the computer shuts down safely before the battery is empty.
- **Outgoing e-mail** typed in once for every app that sends some.
- **Plugins page** with extras for your apps.
- **A guide for every app and every plugin**, written for people who have never done this.
- **Looks like you want it**: light and dark, ready-made looks, any color, your own background picture, text size, letters, the menu, names and pictures of apps, your own links, and a style sheet for experts. It is kept on the server, for all your devices or for one.
- **Tells you when an app is too much** for this computer, worked out from what is free right now.
- **Security updates for the computer itself**, every night if you like.
- **Compare page** for VPNs, Usenet providers and indexers, sorted by popularity or cost, with prices read from the companies' own pages.
- **Careful updates**: settings are copied first, and the old version comes back by itself if the new one does not start. Let them run at night, or press the button yourself. Immich gets more: its photos are counted and opened before and after, and an Immich you had before is never touched.

## Update

Your apps: on their own page under Settings, or all at once under Settings, Updates, where you can also let them update at night.

OneClickarr itself: press **Update** under Settings, Updates. If the new version does not start, the old one comes back by itself. Installing it again the same way also updates it. That is the way on Windows, a Mac and a NAS. Your settings stay, and your apps keep running.

## Remove

If you connected a network drive or an extra disk, only the connection goes. Everything on it stays.

One app: press the three dots next to it, then **Delete**. It asks for your password and takes the app away with its settings. They wait in the trash for 30 days, in case you change your mind. Your movies, music, books and photos stay. To take an app away but keep its settings, use **Remove** under Settings on its page.

Everything:

- **Linux and Raspberry Pi:** the line from above with this end: `| sudo bash -s -- --remove`
- **Windows:** Settings, Apps, OneClickarr, Uninstall
- **Mac:** `bash ~/.oneclickarr/OneClickarr.command --remove`
- **NAS:** write `remove` in the line `DO` of the project, and start it once more

This takes away OneClickarr and the apps it installed. Your media and the settings of your apps stay. To delete the settings too, delete the folder `/opt/oneclickarr`. If you switched on the security updates for your Linux, they stay on, because they belong to the computer.

## Forgot the password?

This is for Linux. The guide [Signing in](catalog/signin.md) has the other systems. Your apps are not touched.

```
sudo rm /opt/oneclickarr/page/account.json
curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash
```

The installer shows the setup code again, and you choose a new password.

## Safety

- **Keep it at home.** Do not open port 8484 or the ports of your apps to the internet. To reach your server from elsewhere, install Tailscale from the App store.
- Docker opens the ports of your apps past the `ufw` firewall. On a home network your router keeps strangers out. On a rented server you need the provider's firewall in front of it, so the installer stops there and explains what to do first.
- The page and the page for your family turn away everybody who comes from the internet, until the owner allows it in the settings.
- Apps only open on the kind of address that your router protects (IPv4). Helpers without a password, such as FlareSolverr, are not open to your home network at all.
- Other apps on the same computer can't use your sign-in, because the page sends a key along that only it has.
- OneClickarr has two parts. The page you see has no access to Docker. A second part does, and takes only a short list of requests from the page. It has no port of its own. Still, someone with the OneClickarr password can install and remove apps, so pick a good one.
- The login for your apps is kept in a file that only the administrator of the computer can read, because new apps need it. Do not use a password you use elsewhere.
- The page for your family is off until you switch it on. It has a port and a container of its own, can't reach Docker, and knows only what it shows.
- OneClickarr sends nothing to its makers. The apps contact their own services, for example for posters and updates.

## Where things are

| What | Where |
| --- | --- |
| Movies, shows, music, books | `media` in the main folder you chose |
| Downloads | `downloads` in the main folder |
| Settings of your apps | `/opt/oneclickarr/config` |
| Copies made before an update of an app | `/opt/oneclickarr/backups` |

The settings of your apps are ordinary files. The Backups page copies them, together with your photos and files.

## Images

Every app comes from its own makers when they publish an image. Some don't. For those, OneClickarr uses the image most people use:

| App | Image by |
| --- | --- |
| Sonarr, Radarr, Lidarr, Prowlarr, Bazarr, SABnzbd | LinuxServer.io |
| Unbound | klutchell |
| Watchtower | nickfedor (the original project has ended) |

## Use it for what you may use

OneClickarr has no media and no links to any. What you may download or copy depends on where you live. Use it for your own discs, for free works and for what you have the right to.

## For developers

No build step: Python's standard library and plain JavaScript. The only packages, for listing the folders of a NAS, are in `vendor/`.

- `catalog/` describes the apps. A new app is a folder with `app.json` and `guide.md`, and its name in `order.json`. Plugins are listed in `plugins.json`, with a guide each in `plugins/`.
- `oneclickarr/page.py` is the web page, and `helper.py` the part that talks to Docker. It is made of many small parts, and every file says in its first lines what it does.
  - **Apps:** `catalog.py` (the App store), `connect.py` (sets them up and links them), `plugins.py`, `people.py` and `bosses.py` (accounts and admins), `single.py` and `enter.py` (one login, the Open button), `anyapp.py` and `mine.py` (any other app), `line.py` (the install line)
  - **What was there before:** `bring.py`, `same.py`, `come.py`, `others.py`, `outsiders.py`, `already.py`
  - **Files and drives:** `files.py` (the file explorer, in a container without internet; it can change your media, and only look at the rest of the computer), `storage.py`, `shelves.py` (folders from before), `fast.py` (downloads on an SSD first), `anime.py` (anime apart from TV shows), `drives.py`, `boxes.py`, `nas.py`, `snmp.py`, and `wipe.py`, the only file that can erase a disk. Its rules are at the top.
  - **Network:** `proxy.py`, `dns.py`, `far.py`, `x509.py`, `seal.py` and `trust.py` (certificates)
  - **Looking after it:** `care.py` (watches, messages, updates at night), `mend.py`, `repair.py`, `heal.py` and `cures.py` (Fix it), `backup.py` with [restic](https://restic.net), `keep.py` (history, trash, test of the backup), `ups.py` with [NUT](https://networkupstools.org), `patches.py`, `able.py` (what works on this computer)
  - **Other systems:** `outside.py`, `begin.py`, and the folders `windows/`, `mac/` and `nas/`
- `python3 -m unittest discover tests` checks the catalog and the guides.

The icons are from [Lucide](https://lucide.dev) and [Simple Icons](https://simpleicons.org), the fonts are [Inter](https://rsms.me/inter/), [Nunito](https://github.com/googlefonts/nunito), [Source Serif](https://github.com/adobe-fonts/source-serif) and [Atkinson Hyperlegible Next](https://github.com/googlefonts/atkinson-hyperlegible-next). Their licenses are in `licenses/`. App names and logos belong to their owners. OneClickarr is not connected to any of them.

## License

OneClickarr is free software under the [GNU Affero General Public License, version 3](LICENSE). You may use, share and change it. Whoever gives a changed version to others, or lets others use it over a network, has to share the changes under the same license. It comes without a warranty.
