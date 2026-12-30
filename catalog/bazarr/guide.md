# Start here
## What it does
Bazarr finds subtitles for your movies and shows, in your language, and puts them next to the video. New titles get theirs by themselves. The widget on your [Status page](page:) shows what is still missing.
## Pick a subtitle site
The easiest one is OpenSubtitles.com:
1. Make a free account at [opensubtitles.com](https://www.opensubtitles.com) and confirm the mail they send.
2. Open the [Settings](page:app/bazarr/settings) of Bazarr here, type the username and password and press Save.
More sites are in Bazarr itself, under **Settings**, then **Providers**. Some need no account.
## Subtitles for what you already have
New movies and episodes get subtitles by themselves. For older ones:
1. [Open Bazarr](app:/series) and sign in with your app login.
2. Click **Mass Edit** at the top, tick everything, pick the profile **My language** and press **Save**. Do the same under **Movies**.
3. Open **Wanted** and press **Search All**.
# Do more with it
## Subtitles come too early or too late
In Bazarr, open the episode, click the wrench next to the subtitle, then **Sync**.
## Nothing in your language?
The plugin [Lingarr](guide:lingarr) translates the subtitles you do have.
## How Bazarr chooses
Every subtitle gets a score that says how well it fits your file. Bazarr only takes good ones, and looks for a better one for some days. If a subtitle comes from the same release as your video, it fits to the second.
## Pick one yourself
1. Open a movie or an episode in Bazarr and press the person icon or **Search**.
2. The list shows each subtitle with its score. Higher is better.
3. Press the download button. If it does not fit, come back and try the next one.
## Two languages
1. Open **Settings**, then **Languages**.
2. Add the second language under **Languages Filter**.
3. In the list of language profiles below it, edit **My language** and add the second one there too. Press **Save** at the top.
## See what is going on
- The widget on your [Status page](page:) lists what is missing, with a button to search right away.
- **Wanted** lists every movie and episode without a subtitle.
- **History** shows what was found, and where.
- **System**, then **Providers**, shows sites that are taking a break after too many questions.
# When you need help
## If something goes wrong
- **Nothing is downloaded.** Check **System**, then **Providers**. The free account of OpenSubtitles.com has a limit per day, and goes on the next day.
- **The sites know nothing.** Very new or rare titles often have none. Add one or two more sites under **Settings**, then **Providers**.
- **The subtitle is there, but Jellyfin does not show it.** Scan the library in Jellyfin, then switch it on with the speech bubble in the player.
- **Strange letters.** Bazarr can fix that: open the episode, click the wrench, and try **Common Fixes**, or pick another subtitle.
