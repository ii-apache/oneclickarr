# OneClickarr

Set up your own media server by clicking. OneClickarr runs in your browser. You pick apps from an App store, and it downloads them, sets them up and connects the ones that need each other, such as SABnzbd with Sonarr.

![The Status page](docs/status.png)

- **App store** with 50 apps for movies, shows, music, books, audiobooks, comics, requests, downloads, photos, documents, files, ad blocking, a smart home and looking after the server. Stacks install everything for one purpose with one press. Nothing is installed until you choose it.
- **One login** for all your apps. OneClickarr makes the accounts, so there are no default passwords left, and the Open button signs you in. If you like, Authelia comes along for real single sign on.
- **Any app that runs in Docker**: paste its name, its link or its setup text, and it works like the ones from the App store.
- **Certificates made by your own server**, so apps such as Vaultwarden open with a lock and nobody has to buy a domain.
- **One search for everything**: press `/` or Ctrl K and type what you want, such as "torrent", "quiet hours" or "restart sonarr". It finds apps, settings, guides, plugins and things to do.
- **Status page** that shows whether everything runs and what still needs you. Monitoring apps such as Scrutiny and Uptime Kuma show their results there too. It is live: numbers, downloads and stopped apps change by themselves, without reloading the page. It is made of widgets: move them, change their size, give them a name and a color, or take them away. A bell shows the messages of every app.
- **Files page** with a file explorer. Upload, move and rename, and what you delete stays in the trash for 30 days.
- **NAS, RAID and extra disks**: OneClickarr finds a NAS on your network and connects it. Pick what you want to keep there, and it takes along what you have.
- **Containers you already had** are found and taken in by themselves: nothing is moved or restarted, and their plugins and accounts show up too.
- **Disks**: make a RAID or wipe disks after a clear warning and with your password, and see how every disk is doing. A RAID you have already is only opened, never changed.
- **Encrypted DNS** for your whole home, with one button.
- **What you already have is used**: your own Gluetun, backups with restic, Borg and others, a UPS with NUT or apcupsd, Watchtower, and the names in Nginx Proxy Manager, Traefik or Caddy. OneClickarr finds them, works with them and changes nothing about them. Each has a switch.
- **It grows with your apps**: it starts small, and every app adds something. Sonarr brings the widget Coming up, Seerr the requests with Yes and No, Nginx Proxy Manager names with a lock, Uptime Kuma the watch over your apps.
- **Backups** every night to a USB disk, a NAS, an online provider or another server, locked with your own key. Get back one file, one app, or the whole server on a new computer. Once a month OneClickarr tests whether the backup really works.
- **Accounts**: add a person once, and they get their own login in every app you pick. Make somebody an admin to share the work. The owner always stays the owner.
- **A page for your family**: what works, their apps, how to set up a phone or TV, and a button to say that something is broken.
- **Messages on your phone** through ntfy, Discord or e-mail when something needs you, with quiet hours and a weekly report. OneClickarr looks several times before it says that something is wrong.
- **Fix it**: one button that finds out why an app does not work and repairs it, from a wrong right on a folder to a damaged database. It keeps a copy first.
- **History with undo**, and a trash that keeps deleted apps for 30 days.
- **Downloads that behave**: slower while somebody watches or during the day, and paused before a disk is full.
- **What takes up space**: the largest titles, what nobody watched for a year, and what is there twice.
- **Easy addresses** such as jellyfin.home, and several computers on one page.
- **Look only**: a mode that shows everything and changes nothing, for the first days on a server that is in use.
- **UPS**: connect one, and the computer shuts down safely before the battery is empty.
- **Outgoing e-mail** typed in once for every app that sends some.
- **Plugins page** with extras for your apps.
- **A guide for every app and every plugin**, written for people who have never done this.
- **Looks like you want it**: light and dark, ready-made looks, any color, your own background picture, text size, letters, the menu, names and pictures of apps, your own links, and a style sheet for experts. It is kept on the server, for all your devices or for one.
- **Tells you when an app is too much** for this computer, worked out from what is free right now.
- **Security updates for the computer itself**, every night if you like.
- **Compare page** for VPNs, Usenet providers and indexers, sorted by popularity or cost, with prices read from the companies' own pages.
- **Careful updates**: settings are copied first, and the old version comes back by itself if the new one does not start. Let them run at night, or press the button yourself.

![The App store](docs/store.png)

## What you need

- A computer that can stay on. An old laptop, a small PC, a NAS or a Raspberry Pi 4 or 5 will do.
- 4 GB of memory for a few apps, 8 GB for many.
- An internet connection.

Docker runs the apps. The installer adds it when it is missing. A Docker you have already is used and left as it is.

### Where it runs

| System | How to install it | Tried from start to end |
| --- | --- | --- |
| Ubuntu 24.04, Linux Mint 22 | `install.sh` | Yes |
| Debian 12 and 13 | `install.sh` | Yes |
| Fedora 45, also with SELinux | `install.sh` | Yes |
| Arch | `install.sh` | Yes |
| openSUSE, Raspberry Pi 4 and 5 (64-bit) | `install.sh` | Not tried yet |
| Windows 10 and 11 | `windows/OneClickarr.cmd` | Not tried yet |
| Mac with Apple or Intel chip | `mac/OneClickarr.command` | Not tried yet |
| UGREEN (UGOS Pro), Synology, QNAP, Unraid, TrueNAS, OpenMediaVault | `nas/docker-compose.yml` | Not tried yet |

"Not tried yet" means that it was only tried in a copy of that system on another computer. The first look tells you what fits on yours, and changes nothing. If something does not work, please open an issue.

## Install

### Linux and Raspberry Pi

Download and unpack it, open a terminal in its folder, and look first. This changes nothing:

```
sudo ./install.sh --check
```

Then install it:

```
sudo ./install.sh
```

If port 8484 is in use, pick another one: `sudo ./install.sh --port 8585`

### Windows 10 and 11

Double-click `OneClickarr.cmd` in the folder `windows`. If Linux for Windows (WSL) is missing, it is added, and the computer may have to restart once.

### Mac

Press Control, click `OneClickarr.command` in the folder `mac`, and choose Open. It never asks for your password.

### NAS

Install Docker from the app center of your NAS, make a new project there, and paste the text of `nas/docker-compose.yml`. The log of `oneclickarr-setup` tells you the rest.

### After that

You get an address and a setup code. Open the address in a browser and enter the code. Two short pages later you are in the App store. Start with Jellyfin.

What is different on each system is in the guide [Your computer](catalog/systems.md).

## Update

Your apps: on their own page under Settings, or all at once under Settings, Updates, where you can also let them update at night.

OneClickarr itself: get the new version and install it again the same way. Your settings stay, and your apps keep running. On Linux you can unpack it in any folder: the installer finds the one that runs and goes on with its settings.

## Remove

If you connected a network drive or an extra disk, only the connection goes. Everything on it stays.

One app: press the three dots next to it, then **Delete**. It asks for your password and takes the app away with its settings. They wait in the trash for 30 days, in case you change your mind. Your movies, music, books and photos stay. To take an app away but keep its settings, use **Remove** under Settings on its page.

Everything:

- **Linux and Raspberry Pi:** `sudo ./install.sh --remove`
- **Windows:** Settings, Apps, OneClickarr, Uninstall
- **Mac:** `bash ~/.oneclickarr/OneClickarr.command --remove`
- **NAS:** write `remove` in the line `DO` of the project, and start it once more

This takes away OneClickarr and the apps it installed. Your media and the settings of your apps stay. To delete the settings too, delete the folder `/opt/oneclickarr`. If you switched on the security updates for your Linux, they stay on, because they belong to the computer.

## Forgot the password?

This is for Linux. The guide [Signing in](catalog/signin.md) has the other systems. Your apps are not touched.

```
sudo rm /opt/oneclickarr/page/account.json
sudo ./install.sh
```

The installer shows the setup code again, and you choose a new password.

## Safety

- **Keep it at home.** Do not open port 8484 or the ports of your apps to the internet. To reach your server from elsewhere, install Tailscale from the App store.
- Docker opens the ports of your apps past the `ufw` firewall. On a home network your router keeps strangers out. On a rented server you need the provider's firewall in front of it.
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
  - **What was there before:** `bring.py`, `come.py`, `others.py`, `outsiders.py`, `already.py`
  - **Files and drives:** `files.py` (the file explorer, in a container without internet that only sees your media), `storage.py`, `drives.py`, `boxes.py`, `nas.py`, `snmp.py`, and `wipe.py`, the only file that can erase a disk. Its rules are at the top.
  - **Network:** `proxy.py`, `dns.py`, `far.py`, `x509.py`, `seal.py` and `trust.py` (certificates)
  - **Looking after it:** `care.py` (watches, messages, updates at night), `mend.py`, `repair.py`, `heal.py` and `cures.py` (Fix it), `backup.py` with [restic](https://restic.net), `keep.py` (history, trash, test of the backup), `ups.py` with [NUT](https://networkupstools.org), `patches.py`, `able.py` (what works on this computer)
  - **Other systems:** `outside.py`, `begin.py`, and the folders `windows/`, `mac/` and `nas/`
- `python3 -m unittest discover tests` checks the catalog and the guides.

The icons are from [Lucide](https://lucide.dev) and [Simple Icons](https://simpleicons.org), the fonts are [Inter](https://rsms.me/inter/), [Nunito](https://github.com/googlefonts/nunito), [Source Serif](https://github.com/adobe-fonts/source-serif) and [Atkinson Hyperlegible Next](https://github.com/googlefonts/atkinson-hyperlegible-next). Their licenses are in `licenses/`. App names and logos belong to their owners. OneClickarr is not connected to any of them.
