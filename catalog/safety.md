# Start here
OneClickarr is careful by itself, and this page explains what it does and where the switches are. All of them are in [Settings, Safety](#/settings/safety).
## On a server that is in use

1. During the first visit, leave **Only look for now** switched on. OneClickarr then shows everything and changes nothing.
2. Read the list under **Look around on this computer**. It says which ports are taken, how much room there is, and what else runs.
3. When you are ready, switch **Look only** off. It shows what changes from then on, and asks for your password. Start with one app, and use it for a day before you go on.

For the first hour after that, OneClickarr watches over everything that ran before. If a container of yours stops running, OneClickarr goes back to only looking by itself and tells you which one it is.

OneClickarr never touches your firewall, your router, or containers you did not bring in.
## What needs your password

Some steps can't be taken back. For these, OneClickarr shows what will happen, and asks for your password:

- deleting an app, or something in the trash
- [wiping disks and making a RAID](#/guides/storage/make-a-raid-or-wipe-disks)
- making somebody an [admin](#/guides/people/admins)
- showing the key of your backups
## What is open, and to whom

- **At home:** this page and the pages of your apps, each behind its own password. The App store says so when an app has none.
- **From the internet: nothing.** OneClickarr opens no door in your router. If one is open by mistake, this page still turns away everybody who comes from outside.
- **Away from home** you use [Tailscale](#/app/tailscale). It lets in only the devices that you added.
- **Helpers without a password,** such as FlareSolverr and Unbound, only answer your other apps.
- **Your apps don't see your sign-in.** Another app on this server can't use it to open OneClickarr.

Please don't open ports in your router for the apps. Many of them were made for use at home, and people on the internet look for open ones all day.
## A server that you rent

It stands on the internet itself, without a router in front of it, and Docker opens the ports of apps past firewalls such as `ufw`. The installer stops there and tells you. Set the firewall of your provider so that only SSH gets in, then install with `--anyway`.

1. On your own computer, type `ssh -L 8484:localhost:8484 you@your-server` with the names of your server.
2. Leave that window open, and open `http://localhost:8484`.
3. Install Tailscale as the first app. After that you don't need the line any more.
## Something went wrong

- **Fix it.** It is behind the three dots of every app, and in the search. When something is wrong, the button shows by itself. It starts with the small things, such as folders, rights, the VPN and the links to other apps. If that does not help, it goes back to the version from before, or to the last good copy of the settings. Only at the very end does it build the app anew, and it keeps a copy of everything first. Your movies and other files are never touched.
- **Undo.** The [History](#/history) lists every change, with an **Undo** button where there is a way back. The version from before an update is kept for a week.
- **The trash.** A deleted app waits there for 30 days with all its settings. Your movies and other files are never deleted with an app.
## Backups

A backup is the only help when a disk dies. [Set one up](#/backups) on another disk, a NAS or online. Once a month OneClickarr tests it: it brings one app back into a corner of its own, starts it there, and tells you whether that worked.
# More about it
## Before a disk is full

Downloads pause when little room is left, and go on when there is room again. [What takes up space](#/space) shows the largest titles, what nobody watched for a year, and files that are there twice.
## Updates

They are up to you. In [Settings, Updates](#/settings/updates) you can let your apps update at night, when nobody watches. Each app is saved first, and when a new version does not start, the old one comes back by itself. Some apps can be left out.
## Security updates for the computer itself
Linux gets small repairs against attacks almost every week. In [Settings, Updates](#/settings/updates/patches) you can let this computer install them by itself. It uses the way that Ubuntu, Mint and Debian made for this.

- **Only repairs for safety** are installed, no new versions of anything.
- **Some need a restart,** about once a month. You choose: you get a message, or the server restarts at night. It only does so when nobody watches, nothing downloads and no backup runs.
- **Switched on already?** Then OneClickarr sees that, shows it, and changes nothing.
## Before you ask yourself whether something is safe
- **Updating** is safe. The old version is kept.
- **Restarting an app** is safe. Whoever is watching has to press play again.
- **Deleting an app** never deletes your movies. Its settings wait in the trash for 30 days.
- **Deleting in Radarr or Sonarr** can delete the movie or show itself. They ask first.
- **Unplugging a disk** while everything runs is not safe. Shut the computer down first.
