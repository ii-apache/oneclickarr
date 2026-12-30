# Start here
## What it does
Emby shows your movies, shows and music with posters and descriptions, and plays them on your TV, phone or in the browser.
## First look
1. [Open Emby](app:/) and sign in with your app login. Your Movies, Shows and Music folders are there already.
2. Put a movie in your Movies folder. It shows up after a minute or two.
## Watch on your TV or phone
Install the app **Emby** and type the address you see when Emby is open in your browser.
## Names that Emby understands
- **A movie:** `Movies/Title (Year)/Title (Year).mkv`
- **An episode:** `TV/Show (Year)/Season 01/Show - S01E01.mkv`
Radarr and Sonarr name everything like this by themselves.
## Good to know
Some apps and converting video with the graphics chip need a paid key called Emby Premiere. [Jellyfin](guide:jellyfin) is very similar and completely free.
# Do more with it
## Give your family their own account
The easiest way is the [Accounts page](#/people) of OneClickarr, which makes the login in Emby and in other apps at once. In Emby, click the gear, then **Users**, to choose what each person may see.
## The wrong poster or title
Click the three dots on the movie, then **Identify**, type the right title and year, and pick the right one.
## Get subtitles
Each person picks a language under their picture, then **Subtitles**. To find missing ones, add the plugin [Open Subtitles](page:plugin/emby/open-subtitles) or install [Bazarr](guide:bazarr).
# When you need help
## If something goes wrong
- **A movie does not show up.** Click the three dots on the library, then **Scan Library Files**.
- **A video stutters.** Choose a lower quality with the gear while you watch. Without Emby Premiere, the processor does all the work.
- **An app asks for Emby Premiere.** Some apps only play for a minute without it. The browser is free.
