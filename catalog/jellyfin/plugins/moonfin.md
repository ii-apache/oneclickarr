## What it does
Moonfin is another way to look at your Jellyfin: large pictures, rows you can arrange, and one look on phone, TV and computer. Your movies, accounts and what you watched stay the same.
## Install
1. Press **Add** at the top of this page. It is a large download, so give it a few minutes. Jellyfin starts again at the end.
OneClickarr adds everything Moonfin uses and sets it up:
- **Moonbase**, Moonfin's own plugin. It keeps everyone's settings the same on every device.
- [File Transformation](page:plugin/jellyfin/file-transformation) puts a Moonfin button in Jellyfin's own page.
- [Intro Skipper](page:plugin/jellyfin/intro-skipper) finds the intros that Moonfin can skip.
- [Open Subtitles](page:plugin/jellyfin/open-subtitles) lets you search for subtitles inside Moonfin.
- If you have [Seerr](guide:seerr), it is connected too. If you install Seerr later, that happens by itself.
## Try it in the browser
1. Open Jellyfin as you always do, or [press here](app:/). Moonfin is the first page now. The first time, click your server in the list, then sign in with your app login, which is the same as for Jellyfin.
2. Need Jellyfin's own page, for example for its Dashboard? [It is here](app:/web/index.html). There is also a button for it on the page of Jellyfin in OneClickarr.
Jellyfin's own apps for phones and TVs stay as they were. If you remove Moonfin, Jellyfin's own page comes back by itself.
## Put it on your phone or TV
1. Get **Moonfin** from the app store of your device: [iPhone, iPad, Apple TV and Mac](https://apps.apple.com/app/moonfin/id6761283970), [Android and Android TV](https://play.google.com/store/apps/details?id=org.moonfin.androidtv), [Fire TV](https://www.amazon.com/Moonfin/dp/B0H76BG3DW) or [Linux](https://flathub.org/en/apps/io.moonfin.moonfin). On Windows it is in the Microsoft Store.
2. Open it while you are at home. If it does not find your server, type the address of Jellyfin from your browser, but only up to the number, for example `http://my-server:8096`.
3. Sign in with your app login.
## What is different from Jellyfin
Moonfin shows the same movies from the same server, with another look. It has a large picture at the top, rows you can arrange, and it asks for new movies without leaving the app. What you watched stays the same in both, so you can change back and forth.
## Arrange the home page
1. In Moonfin, open **Settings** and look for the home page.
2. Choose which rows you want to see and move them up or down.
Because Moonbase keeps your settings, your phone and TV look the same after you sign in there.
## One thing only you can do
Open Subtitles needs a free account of your own. [Its guide](page:plugin/jellyfin/open-subtitles) shows how. Everything else works without it.
## Ask for movies in Moonfin
Your own account is connected to Seerr already. Other people do this once: in Moonfin, open **Settings**, **Integrations**, **Seerr**, and sign in with their Jellyfin login.
## Good to know
- Messages to phones go through a server of the Moonfin team. To switch that off, [open Jellyfin](app:/web/index.html), go to **Dashboard**, **Plugins**, **Moonbase**, then **Notifications**.
- If the Moonfin button does not show in Jellyfin, press Ctrl and F5 together to load the page again.
- Removing Moonfin leaves the other three plugins in place. You can remove each one on its own page.
## If something goes wrong
- **The page stays empty or says "Error processing request".** This can happen right after an update of Jellyfin, until Moonfin has a new version too. Use [Jellyfin's own page](app:/web/index.html) until then, and press **Remove** and **Add** here after a few days.
- **It does not find the server on the TV.** Type the address by hand, with `http://` in front.
- **Requests do not work.** Sign in to Seerr once in the settings of Moonfin.
