# Start here
A server that has been running for a while often has its own VPN, backups, names, updates or UPS. OneClickarr looks for them, uses them and changes nothing about them.

What it found is under [Settings, Already on this computer](#/settings/already). Each part has a switch. Switch one off, and OneClickarr acts as if it did not see it.
## Containers that run already

OneClickarr sees every container on this computer, also the ones it did not make.

- **Apps it knows**, such as your own Sonarr or Jellyfin, are taken in by themselves. They get their widget, their plugins and accounts. Nothing is moved, restarted or made anew, and nothing is written into their settings.
- **Apps it does not know** are shown with their name, icon, log and a button to restart them. You can also [pick a number](#/guides/anyapp/show-a-number-on-the-status-page) for the Status page, and put them into the backup.
- **Their updates stay off** until you switch them on.
- **Apps without a web page**, such as Diun and Unbound, come in too. OneClickarr then only looks whether they run.
- **An app that has no login**, such as an AdGuard Home without users, comes in without asking you for one.
- **Transmission and NZBGet** are not in the App store. If you have one, Radarr, Sonarr and the others from the App store use it.
- **A new app that could work with yours** asks first. When you install Jellyfin next to your own Sonarr, for example, the Status page asks **Connect your Sonarr to Jellyfin?** Press **Connect**, and OneClickarr saves a copy of Sonarr's settings and adds what is needed. Press **Leave it as it is**, and nothing happens. The page of the app has the button for later.
- **Your download apps** are never paused or slowed by OneClickarr, unless you switch that on under [Downloads and space](#/settings/downloads).

The App store shows a card on top while something is still waiting: **You already have 3 of these apps**, for example. Press **Bring them in**, take the tick off what should stay out, and press the button. That also works while **Look only** is on, because the button switches it off after you typed your OneClickarr password. **Not now** puts the card away until another app turns up.

You don't want that for one of them? Press its three dots, then **Let go**. The container goes on as before. The switch for all of them is in [Settings](#/settings).
## One login for all of them

The account you have in an app from before can get the name, e-mail address and password you gave OneClickarr. It is the same account, with everything in it. No second one is made.

1. While bringing them in, switch on **Use my OneClickarr login in them** and type the login you have there now. For apps that are in already, open [Apps you already have](#/bring) and look for **One login for the apps you had**.
2. Under each app you see which account changes. If several accounts there manage everything, pick yours.
3. Press **Change my login**. OneClickarr saves a copy of the settings, changes the account, signs in with the new login and compares the accounts. If anything is different from what it should be, your old login comes back.

What stays:

- **Bindery and Nextcloud** keep the username, and **Komga** keeps the e-mail address. These apps can't change them. RomM keeps the address too when you sign in there through another service.
- **Transmission, AdGuard Home, Seerr, Plex and Vaultwarden** can't be changed from here. The page says for each one where you do it.
- **Your e-mail address** everywhere, as long as none is typed under [Settings, Logins](#/settings/logins).
- **Accounts of other people.** If one of them has the name you want, nothing is changed in that app, and you are told.

Afterwards, phones and TVs may ask you to sign in once more. Sonarr, Radarr, Lidarr and Prowlarr get the new login of a download app by themselves. A dashboard or a script that uses the old login needs the new one from you.
## Your own Tailscale

OneClickarr uses the Tailscale you have and never sets up a second one next to it. It only reads its name and address. There are no buttons to stop, restart, update or remove it, so nobody who is connected through it gets cut off. One that belongs to another container, such as a bot, is left alone the same way.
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

If you also let OneClickarr make a backup and pick a folder that another program uses, it makes a folder of its own in there, called `OneClickarr backup`. The copies of the other program are never touched.

It only looks. Bringing something back is done with the program that made the copy.
## Your UPS

If this computer already watches a UPS with NUT or apcupsd, the battery is on the Status page, also when the UPS hangs on another computer or a NAS. Shutting down stays the job of the program you have, so there are never two that switch the server off. A UPS on a USB cable that another program holds is not taken over either.
## Your own ntfy

If you had ntfy before, OneClickarr reads which topics your apps write to, and which ones have messages. It takes the one most of them use, so its own messages arrive where the others do, and the bell on the Status page shows all of them. If your ntfy asks for a login, it uses the access token that your apps have for it. It sends nothing for this and changes nothing, in ntfy or in your apps.

Some people let their apps write to ntfy without a login, but only let themselves read. OneClickarr understands that as well. It sends like your other apps do, and reads the messages for the bell from the file of ntfy.

**An app sends to ntfy.sh by mistake.** This happens when only the topic was typed in the app, and not the address of your ntfy. The messages then go to the internet, and your phone never gets them. OneClickarr shows this as a notice. Press **Send them to my ntfy** under [Messages](#/settings/alerts), and it corrects the address in the app after saving a copy of its settings.

Is it the wrong topic? Pick another one under [Messages](#/settings/alerts/phone). The switch **Use the topics of your own ntfy** is under [Already on this computer](#/settings/already/own_ntfy).
## Your own DNS

An AdGuard Home whose servers you chose yourself keeps them. OneClickarr shows whom it asks and whether that way is encrypted, also when Unbound stands in between. See [Encrypted DNS](#/settings/network/dns).
## Automatic updates

You have Watchtower, or a Diun that tells you about updates? Then there is a list of what it looks after. Apps you brought in and that Watchtower covers are left out of OneClickarr's own updates at night, so nothing is updated twice.

Apps from the App store are always updated by OneClickarr, because it saves a copy first and can go back.

Before it updates one that was here before, OneClickarr looks whether the container would find the same folders again. If a drive is not connected, or its compose file would now give it another folder, nothing is changed and you are told why. **Immich** is never updated, because its photos and its database have to stay together.
## Your own names

If Nginx Proxy Manager, Caddy or Traefik gives your apps names, the **Open** buttons and the family page use them, with the certificate you have. There is nothing to set up, and OneClickarr doesn't make names of its own next to yours. [Settings, Network](#/settings/network) shows what it found.

Each name is tried twice before it is used:

1. The server looks it up, also in your own AdGuard Home, and asks your proxy for it.
2. The phone or computer in front of you tries it too. If it doesn't find the names, or doesn't know your certificate, the apps open with their numbers there.

- **Signing in:** at your own name an app shows its own sign-in page, because OneClickarr can only sign you in at the number.

- **An app without a name:** press its three dots, then **Give it a name**. With Nginx Proxy Manager, OneClickarr makes the entry for you after you typed its login once. For the others it shows the lines to add.
- **Away from the name:** the three dots also have **Open with its number**.
# More about it
## Look only

You want to look first and change nothing at all? Switch on [Look only](#/settings/safety). Everything is shown, and every button that would change something is off. Switching it on or off shows what that means and asks for your OneClickarr password.
# When you need help
## If something goes wrong

- **It looks every 15 minutes.** The page [Already on this computer](#/settings/already) has the button **Look again**.
- **It runs on another computer.** Backups, updates and names are only found on this one. A UPS on a NAS can be connected under [Power cuts](#/settings/power).
- **AdGuard Home does not accept the right password.** After five wrong ones it lets nobody in for 15 minutes. OneClickarr says so, keeps the login you typed and tries it again by itself.
- **It is a program OneClickarr does not know.** Nothing breaks. It is just not shown.
