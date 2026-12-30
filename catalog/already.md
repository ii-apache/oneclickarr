# Start here
A server that has been running for a while often has its own VPN, backups, names, updates or UPS. OneClickarr looks for them, uses them and changes nothing about them.

What it found is under [Settings, Already on this computer](#/settings/already). Each part has a switch. Switch one off, and OneClickarr acts as if it did not see it.
## Containers that run already

OneClickarr sees every container on this computer, also the ones it did not make.

- **Apps it knows**, such as your own Sonarr or Jellyfin, are taken in by themselves. They get their widget, their plugins and accounts, and are connected to the apps from the App store. Nothing is moved, restarted or made anew.
- **Apps it does not know** are shown with their name, icon, log and a button to restart them. You can also [pick a number](#/guides/anyapp/show-a-number-on-the-status-page) for the Status page, and put them into the backup.
- **Their updates stay off** until you switch them on.
- **Transmission and NZBGet** are not in the App store. If you have one, Radarr, Sonarr and the others use it.

You don't want that for one of them? Press its three dots, then **Let go**. The container goes on as before. The switch for all of them is in [Settings](#/settings).
## Your folders and settings

1. On the first page, OneClickarr shows the folders for movies, shows, music and books that your apps already use. Leave **Use the folders you already have** switched on, and nothing has to be moved.
2. Did you skip that? [Already on this computer](#/settings/already) offers them again under **Your folders**.
3. An app that comes in keeps all its own settings: libraries, quality profiles, indexers and accounts stay as they are.

It reads this from the settings files of Sonarr, Radarr, Lidarr, Jellyfin, Emby, Plex, Audiobookshelf, Kavita and Komga. Photos of Immich and files of Nextcloud are left out on purpose, because a second app in those folders would harm them.
## Your own Gluetun

Download apps from the App store can go through the Gluetun you have.

1. Open [Settings, Already on this computer](#/settings/already/own_vpn) and switch on **Use your own Gluetun**. If you have several, pick one.
2. qBittorrent and SABnzbd move behind it within a minute. The other apps learn the new address by themselves.

- When the VPN is not connected, the download apps have no internet. Nothing goes past it.
- When Gluetun is updated or made anew, the apps follow within a minute.
- Your Gluetun keeps its settings. OneClickarr never starts it again and never opens ports in it.
## Your own backups

OneClickarr knows restic, Borg, Kopia, Duplicati, rsnapshot and similar programs, whether a timer, cron or a container starts them. The Status page shows when each one last ran and whether it worked. If one failed or is late, you get a message.

Is yours missing? Add its folder under [Your own backups](#/settings/already/own_backup). OneClickarr then looks how old the newest file in it is.

It only looks. Bringing something back is done with the program that made the copy.
## Your UPS

If this computer already watches a UPS with NUT or apcupsd, the battery is on the Status page, also when the UPS hangs on another computer or a NAS. Shutting down stays the job of the program you have, so there are never two that switch the server off.
## Automatic updates

You have Watchtower, or a Diun that tells you about updates? Then there is a list of what it looks after. Apps you brought in and that Watchtower covers are left out of OneClickarr's own updates at night, so nothing is updated twice.

Apps from the App store are always updated by OneClickarr, because it saves a copy first and can go back.
## Your own names

If Nginx Proxy Manager, Caddy or Traefik gives your apps names, the **Open** buttons use them. OneClickarr first checks that a name really leads to that app. If it does not, the button goes to the number as before.

- **An app without a name:** press its three dots, then **Give it a name**. With Nginx Proxy Manager, OneClickarr makes the entry for you after you typed its login once. For the others it shows the lines to add.
- **Away from the name:** the three dots also have **Open with its number**.
# More about it
## Look only

You want to look first and change nothing at all? Switch on [Look only](#/settings/safety). Everything is shown, and every button that would change something is off.
# When you need help
## If something goes wrong

- **It looks every 15 minutes.** The page [Already on this computer](#/settings/already) has the button **Look again**.
- **It runs on another computer.** Backups, updates and names are only found on this one. A UPS on a NAS can be connected under [Power cuts](#/settings/power).
- **It is a program OneClickarr does not know.** Nothing breaks. It is just not shown.
