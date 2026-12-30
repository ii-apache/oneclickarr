# Start here
## What it does
Sometimes a download stops at 12 percent and never moves again, or it turns out to be broken. Sonarr and Radarr then wait forever. Cleanuparr looks every five minutes, and acts when a download
- got nothing new for hours,
- is broken, or could not be sorted in,
- is a program that pretends to be a video.
It removes the download, remembers it as bad, and has Sonarr or Radarr look for a better one. You don't have to do anything.
## First look
[Open Cleanuparr](app:/) and sign in with your app login. The first page shows what it did lately. The widget on your [Status page](page:) shows the same: which downloads it watches, and what it removed.
## How long may a download be stuck?
Open [its settings](page:app/cleanuparr/settings) and choose at **A stuck torrent may wait**. It counts only the time in which nothing at all arrives. As soon as a little arrives, it starts from zero.
- **1 hour** is good if you mostly watch new things, which many people share.
- **3 hours** is right for most people.
- **1 day** is better for old and rare films.
## Good to know
- It works with torrents from qBittorrent and with Usenet downloads from SABnzbd, with either one or with both.
- SABnzbd finds out by itself when a download is broken. Cleanuparr then removes what is left, remembers it as bad and has another one looked for. The waiting time and **Block fake files** are only for torrents, because Usenet downloads don't wait for other people.
- [ntfy](page:app/ntfy) gets one message for each download it removed, and none for anything else.
- Your finished films and shows are never touched.
# Do more with it
## Private sites are left alone
Some torrent sites want you to share for days. Removing such a download early can cost you your account. Cleanuparr never touches downloads from private sites, unless you change that yourself in its page.
## Fake files
With **Block fake files** on, it compares new torrents with a public list of file types that never belong to a film, such as `.exe` and `.lnk`. Only those files are left out. The list is kept by the makers of Cleanuparr.
## What if it removes too much?
1. Choose a longer time in [its settings](page:app/cleanuparr/settings).
2. To keep one download, open Cleanuparr, then **Settings**, **General**, and add its name at **Ignored downloads**.
3. To bring one back, open Sonarr or Radarr, then **Activity**, **Blocklist**, and remove it there. Then search again.
# When you need help
## If something goes wrong
- **Nothing is ever removed.** Look at [its page](page:app/cleanuparr) whether Sonarr, Radarr and your download app (qBittorrent or SABnzbd) are listed under **Connected to**.
- **The same film fails again and again.** Your sites have only bad copies of it. Add another site in [Prowlarr](page:app/prowlarr).
