# Start here
## What it does
Sonarr collects TV shows. You pick a show, and it finds every episode, also new ones as soon as they are out, and puts them in your TV folder.
## What it needs
Sonarr finds nothing on its own. It asks [Prowlarr](guide:prowlarr) where to search, and [SABnzbd](guide:sabnzbd) or [qBittorrent](guide:qbittorrent) does the download. Install these too. OneClickarr connects them.
## Add your first show
1. [Open Sonarr](app:/add/new) and sign in with your app login.
2. Type the name of a show and click the right one.
3. The folder is already filled in. Pick a quality. **HD-1080p** is a good choice for most people, because it looks sharp and is not too large.
4. Tick **Start search for missing episodes** and press the add button.
Follow the progress under **Activity**.
## Shows you already have
1. Click **Library Import** on the left and choose `/data/media/tv`.
2. Check that every folder has the right show next to it and press **Import**.
## Anime
Anime has a folder of its own, `/data/media/anime`, next to your TV shows. You don't have to pick it: OneClickarr looks at each new show and puts anime there, and every other show under TV shows. It does not matter whether you added it here or in Seerr.
- **A show is in the wrong one?** Open it, click **Edit** and pick the other folder. OneClickarr leaves it there from then on.
- **Shows you had before** stay where they are. Under **Settings**, **Downloads and space**, OneClickarr lists the ones in the wrong folder and moves them with one click.
- Cartoons that are no anime stay with the TV shows.
## Good to know
- Only download what you are allowed to. That depends on where you live.
- Not sure which quality is good? [Recyclarr](guide:recyclarr) sets it up with advice that many people trust.
- Files that arrive as packed archives are opened by the plugin [Unpackerr](guide:unpackerr).
# Do more with it
## Choose the episodes you want
When you add a show, **Monitor** decides what Sonarr looks for:
- **All Episodes** gets everything, also what is years old.
- **Future Episodes** gets only what has not been on yet.
- **First Season** is nice for trying out a show.
You can change your mind later. Open the show and click the bookmark next to a season or an episode. A full bookmark means that Sonarr looks for it.
## Pick a download yourself
1. Open the show and click the person icon next to an episode. This is the **Interactive Search**.
2. You see everything that was found, with its size and quality.
3. A red mark means that Sonarr would not take it. Point at it to read why.
4. Press the download button of the one you want.
## The five places in the menu
- **Series** shows everything you follow.
- **Calendar** shows what is on this week.
- **Activity** shows what is downloading now, and what went wrong.
- **Wanted** lists what is still missing. Pick some episodes there and search again.
- **System** tells you when something needs your attention.
## How much room a show takes
One hour in 1080p is usually between 1 and 4 GB, so a season of ten episodes needs about 25 GB. In 4K it can be four times as much. To save room, open the show, click **Edit** and pick another **Quality Profile**. It counts for new downloads.
# When you need help
## If something goes wrong
- **Nothing is found.** Open Prowlarr and search for the show there. If that finds nothing either, you need another site to search. Older shows are often hard to find.
- **It is found, but not downloaded.** Open the **Interactive Search** and point at the red mark. Often the file is too large, or in a quality you did not choose.
- **A download is done, but stays under Activity.** Point at the icon in front of it. If Sonarr is not sure which episode it is, click the person icon on the right and pick the episode yourself.
- **The same broken file comes back.** Remove it under **Activity** and choose **Blocklist and Search**. Sonarr then never takes that file again and looks for another one.
- **There is a number next to System.** Open **Status** there. Each line has a small book that leads to an explanation.
## A message about Allowed Hosts?
You can ignore it at home. It is a tip for people who open Sonarr to the internet, which you should not do.
