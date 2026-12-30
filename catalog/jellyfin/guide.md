# Start here
## What it does
Jellyfin shows your movies, shows and music with posters and descriptions, and plays them on your TV, phone or in the browser. It is free, and nobody else sees what you watch.
## First look
1. [Open Jellyfin](app:/web/index.html) and sign in with your app login. If you add [Moonfin](page:plugin/jellyfin/moonfin), your browser opens with Moonfin, and this link still leads to Jellyfin's own page.
2. Put a movie in your Movies folder. Give each movie a folder of its own with the year, for example `Movies/Night of the Living Dead (1968)/Night of the Living Dead (1968).mkv`. That old movie is free for everyone and a nice first test: get it from the [Internet Archive](https://archive.org/details/night_of_the_living_dead).
3. Shows go in the TV folder, with one folder per season: `My Show (2020)/Season 01/My Show S01E01.mkv`.
4. New files appear after a minute or so. To hurry it up, click the three dots on a library, then **Scan library**.
## Watch on your TV or phone
1. Install the free app **Jellyfin** from the app store of your TV or phone. For an Apple TV, get **Swiftfin** or **Infuse**.
2. Type the address of Jellyfin from your browser, but only up to the number, for example `http://my-server:8096`.
3. Sign in. On a TV, **Quick Connect** is easier: it shows a code that you type in Jellyfin on your phone, under your picture, then **Quick Connect**.
## Give your family their own account
The easiest way is the [Accounts page](#/people). It makes the login here and in your other apps at once.

To choose what somebody may see, or to add a person by hand:
1. [Open Jellyfin](app:/web/index.html), click the three lines at the top left, then **Dashboard**, then **Users**.
2. Press the plus, pick a name and password, and tick the libraries they may see.
## Names that Jellyfin understands
Jellyfin looks up posters and descriptions by the name of the folder. A good name saves you a lot of trouble:
- **A movie:** `Movies/Title (Year)/Title (Year).mkv`. The year tells apart movies with the same title.
- **The same movie in two qualities:** put both files in one folder and end the names with ` - 1080p` and ` - 4K`. Jellyfin shows one movie and lets you choose.
- **An episode:** `S01E05` anywhere in the name of the file. Specials go in the folder `Season 00`.
- **A subtitle:** the same name as the video, then the language, for example `Title (Year).en.srt`.
Do Radarr and Sonarr bring your movies and shows? Then all names are right already.
# Do more with it
## If a video stutters
Your TV may not know the video format, and converting it is hard work for the processor. A graphics chip from Intel or AMD makes it easy, and OneClickarr has set it up if this computer has one.

If a video fails to play since then, switch **Use the graphics chip** off in the [Settings](page:app/jellyfin/settings) of Jellyfin here. For an NVIDIA card, follow [Jellyfin's own steps](https://jellyfin.org/docs/general/post-install/transcoding/hardware-acceleration/nvidia).
## Pictures while you skip
Would you like to see small pictures above the time bar while you skip through a video? Switch them on in the [Settings](page:app/jellyfin/settings) of Jellyfin here. Jellyfin makes them at night.
## The wrong poster or title
1. Click the three dots on the movie or show, then **Identify**.
2. Type the right title and year and press **Search**.
3. Click the right one and confirm.
To change only the picture, pick **Edit images** in the same menu.
## Subtitles and sound in your language
1. Click your picture at the top right, then **Subtitles**. Set **Preferred subtitle language**, and choose under **Subtitle mode** when they show up.
2. Go back and open **Playback**. Set **Preferred audio language**.
Each person sets this for themselves. While you watch, the speech bubble and the note in the player change it for this one video. Missing subtitles? [Bazarr](guide:bazarr) finds them.
## Keep it tidy
- The **heart** puts a title under **Favorites** on the home page.
- **Add to collection** in the three dots puts movies that belong together in one group.
- **Add to playlist** makes a list that plays one after the other, also for music.
- The check mark says that you have seen it. Click it to take that back.
## Watch together from two places
1. Start a movie on the first device and click the icon with the people at the top right. It is called **SyncPlay**.
2. Press **New group**.
3. The others click the same icon and pick your group. Pause and play now count for everyone.
## Next steps
- Watch away from home, safely: [Tailscale](guide:tailscale).
- Let your family ask for movies: [Seerr](guide:seerr).
- A Skip Intro button and more: [plugins](page:app/jellyfin/plugins).
# When you need help
## If something goes wrong
- **A movie does not show up.** Is it in a folder of its own, inside Movies? Is the file finished, and not still downloading? Then press **Scan library** once more.
- **"Playback failed" on one device.** Try the same movie in a browser on a computer. If it works there, update the app on the device, or choose a lower quality with the gear while you watch.
- **It stops to load, but only away from home.** Your internet at home sends more slowly than it receives. Choose a lower quality with the gear.
- **The TV does not find the server.** Type the address by hand, with `http://` in front and the number at the end. The TV has to be in the same network, not in a guest Wi-Fi.
- **Somebody forgot their password.** Give them a new one on the [Accounts page](#/people).
