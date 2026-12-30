# Start here
## What it does
Radarr collects movies. You pick a title, and it finds it, downloads it, gives it the right name and puts it in your Movies folder.
## What it needs
Radarr finds nothing on its own. It asks [Prowlarr](guide:prowlarr) where to search, and [SABnzbd](guide:sabnzbd) or [qBittorrent](guide:qbittorrent) does the download. Install these too. OneClickarr connects them.
## Add your first movie
1. [Open Radarr](app:/add/new) and sign in with your app login.
2. Type the name of a movie, for example Night of the Living Dead, and click the right one.
3. The folder is already filled in. Pick a quality. **HD-1080p** is a good choice for most people, because it looks sharp and is not too large.
4. Tick **Start search for missing movie** and press the add button.
Follow the progress under **Activity**.
## Movies you already have
1. Click **Library Import** on the left and choose `/data/media/movies`.
2. Check that every folder has the right movie next to it and press **Import**.
## Good to know
- Radarr waits until a movie is out on disc or online. Movies that are still in the cinema stay on the list.
- Only download what you are allowed to. That depends on where you live.
- Not sure which quality is good? [Recyclarr](guide:recyclarr) sets it up with advice that many people trust.
- Files that arrive as packed archives are opened by the plugin [Unpackerr](guide:unpackerr).
# Do more with it
## When Radarr starts to look
**Minimum Availability** decides that for each movie:
- **Released** waits until it is out online or on disc. This is the best choice, because earlier files are often bad or fake.
- **In Cinemas** starts on the first day in the cinema.
- **Announced** starts right away.
## Pick a download yourself
1. Open the movie and click **Interactive Search**.
2. You see everything that was found, with its size and quality.
3. A red mark means that Radarr would not take it. Point at it to read why.
4. Press the download button of the one you want.
## Whole series of movies
1. Click **Collections** on the left. Radarr knows which of your movies belong to a series.
2. Click the bookmark of a series to get the missing parts, also ones that come out later.
## How much room a movie takes
A movie in 1080p is usually between 4 and 15 GB, and in 4K between 15 and 80 GB. To save room, open the movie, click **Edit** and pick another **Quality Profile**. What you pick in the [Settings](page:app/radarr/settings) here counts for movies you add later.
## Delete a movie
Open it and click **Delete**. Tick the box that also deletes the folder, or the file stays on your disk. If you do not want it back, tick the box that keeps it off your lists as well.
# When you need help
## If something goes wrong
- **Nothing is found.** Is the movie out already? If it is, search for it in Prowlarr. If that finds nothing either, you need another site to search.
- **It is found, but not downloaded.** Open the **Interactive Search** and point at the red mark. Often the file is too large, or in a quality you did not choose.
- **A download is done, but stays under Activity.** Point at the icon in front of it. If Radarr is not sure which movie it is, click the person icon on the right and pick the movie yourself.
- **The file is broken or in the wrong language.** Open the movie, delete the file, and use the **Interactive Search** to pick another one. If it is still under **Activity**, remove it there with **Blocklist and Search**.
- **There is a number next to System.** Open **Status** there. Each line has a small book that leads to an explanation.
## A message about Allowed Hosts?
You can ignore it at home. It is a tip for people who open Radarr to the internet, which you should not do.
