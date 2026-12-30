# Start here
## What it does
qBittorrent downloads torrents. Sonarr, Radarr and Lidarr hand their downloads to it, so you rarely have to open it.
## Read this first
A torrent is shared by everyone who downloads it, so others can see your internet address. Many people therefore put qBittorrent behind a VPN:
1. Pick one on the [Compare page](page:choose/vpn).
2. Choose **Gluetun VPN** when you install qBittorrent. Already installed? Add [Gluetun VPN](guide:vpn) later, and qBittorrent moves behind it by itself.
You are responsible for what you download and share. By installing qBittorrent you accept its [legal notice](https://www.qbittorrent.org).
## First test
1. [Open qBittorrent](app:/) and sign in with your app login.
2. Get a free torrent, for example from [Linux Mint](https://www.linuxmint.com/download.php) or the [Internet Archive](https://archive.org/details/movies).
3. Press **Add torrent** at the top, pick the file and press **Download**.
From now on Sonarr, Radarr and Lidarr add their own downloads here.
## Good to know
- Finished files stay in `downloads/torrents`, so others can still get them from you. They take no extra room, because the copy in your media folder is the same file.
- To stop sharing after a while, open **Tools**, then **Options**, then **BitTorrent**, and set a limit under **Seeding Limits**.
- For a modern look that also works on phones, add the plugin [VueTorrent](page:plugin/qbittorrent/vuetorrent).
# Do more with it
## The words you will see
- **Seeds:** people who have the whole file. More seeds, faster download.
- **Peers:** people who are still downloading it.
- **Ratio:** how much you gave back. At 1.0 you have shared as much as you took.
- **Magnet link:** a link that does the same as a torrent file. Copy it, press the button with the link at the top, and paste it.
- **Stalled:** it waits, because nobody has the missing part right now.
## Only some of the files
Click a download, then open **Content** below the list. Take away the ticks of the files you do not want.
## Leave some internet for the others
- The easiest way is **Download hours** in the [settings of OneClickarr](#/settings/downloads). It slows downloads down when you want to watch.
- In qBittorrent itself, open **Tools**, then **Options**, then **Speed**. Set a limit for upload if video calls suffer. About 80% of what your internet can send is a good value.
## Delete the right way
Click a download with the right mouse button, then **Remove**. If you also tick the box for the files, only the copy in the downloads folder goes. The movie in your media folder stays.
# When you need help
## If something goes wrong
- **Stalled for hours.** Look at the seeds. With 0 seeds nobody shares it any more. Remove it and pick another one. [Cleanuparr](guide:cleanuparr) does that by itself.
- **Errored.** Usually the disk is full, or a folder can't be written. Press **Fix it** behind the three dots on [its page](page:app/qbittorrent).
- **Very slow.** Pick a download with more seeds, and a VPN server near you.
- **The page only says "Unauthorized".** Open it from OneClickarr again, or in a private window. An old sign-in confuses it sometimes.
## Everything stays at 0
Look at Gluetun VPN first. When the VPN is down, qBittorrent has no internet on purpose.
