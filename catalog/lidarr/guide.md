# Start here
## What it does
Lidarr collects music. You name an artist, and it finds the albums, also new ones that come out later.
## What it needs
Lidarr finds nothing on its own. It asks [Prowlarr](guide:prowlarr) where to search, and [SABnzbd](guide:sabnzbd) or [qBittorrent](guide:qbittorrent) does the download. Install these too. OneClickarr connects them.
## Add your first artist
1. [Open Lidarr](app:/add/search) and sign in with your app login.
2. Type the name of an artist and click the right one.
3. The folder is already filled in. Pick a quality. **Standard** is fine for most people, and **Lossless** is for good headphones and large drives.
4. Tick **Start search for missing albums** and press the add button.
Follow the progress under **Activity**.
## Listen
Finished albums land in your Music folder. [Navidrome](guide:navidrome) and Jellyfin show them.
## Good to know
Lidarr looks up artists in a public music list. If a search gives an error, that list is often just busy, so try again later.
# Do more with it
## Choose the albums you want
Many artists have dozens of albums, singles and live recordings.
- When you add an artist, **Monitor** decides what Lidarr looks for, for example **All Albums** or **Future Albums**.
- The **Metadata Profile** decides what counts as an album. **Standard** leaves out singles and live recordings.
- Later, open the artist and click the bookmark next to an album to switch it on or off.
## Music you already have
[Navidrome](guide:navidrome) and Jellyfin play everything in your Music folder right away. You only need this if Lidarr should know it too, for example to complete an artist:
1. Do not put new music into the Music folder yourself, because Lidarr does not look for it there. Open [Files](page:files), go to **downloads**, make a folder such as `my-music`, and upload it there.
2. In Lidarr, open **Wanted**, then **Manual Import**, and choose `/data/downloads/my-music`.
3. Check which album each song belongs to, and import. Lidarr moves the files to the right place.
Lidarr goes by the tags inside the files. If those are missing or wrong, repair them first with the free program [MusicBrainz Picard](https://picard.musicbrainz.org).
## Pick a download yourself
Open the artist and click the person icon next to an album. You see everything that was found. A red mark tells you why Lidarr would not take it.
## How much room music takes
An album in MP3 is about 100 MB. **Lossless** is about 400 MB, and most people can't hear the difference on a phone.
# When you need help
## If something goes wrong
- **Nothing is found.** Not every site has music. Add one in Prowlarr that lists **Audio**.
- **A download is done, but stays under Activity.** Lidarr is strict: most songs have to match the album. Click the person icon on the right, look at what is different, and import it yourself.
- **An artist or album is missing.** Lidarr uses the free list [MusicBrainz](https://musicbrainz.org). What is not on it can't be added.
