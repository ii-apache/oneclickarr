# Start here
## What it does
Some torrents arrive packed in archives, and Sonarr and Radarr can't open them. Unpackerr does it for them. There is nothing to do: it looks every minute, and clears up after itself.
## Is it working?
Open [its log](page:app/unpackerr/log) here. You see the apps it found, and later each archive it opened.
## Good to know
- Only torrents need this. SABnzbd unpacks its own downloads.
- For a short time a file takes twice the room, because the archive stays for sharing.
- If you add Sonarr, Radarr or Lidarr later, it is connected by itself.
# Do more with it
## What happens, step by step
1. A torrent is finished, but it is a set of files that end in `.rar` or `.r00`.
2. Sonarr or Radarr says that there is no video in it, and waits.
3. Unpackerr opens the archive in the same folder.
4. Sonarr or Radarr sees the video and files it. Unpackerr clears up after itself.
# When you need help
## If something goes wrong
- **A download still waits after ten minutes.** Look at [the log](page:app/unpackerr/log). "Wrong password" means that the archive is locked, and nearly always fake.
- **"No space left".** The disk is full. Unpacking needs as much room as the archive once more.
- **"Permission denied".** Press **Fix it** behind the three dots on [its page](page:app/unpackerr).
