# Start here
## What it does
Seerr is the wish list for your family. They search for a movie or show and press a button. You say yes, and the rest happens by itself.
## First look
1. [Open Seerr](app:/). Sign in with your app login, which is also your Jellyfin account.
2. Search for a movie or show and press **Request**. Radarr or Sonarr takes over from there.
3. When it has arrived, Seerr shows it as available, and it is in Jellyfin.
## Let your family ask for things
1. Give each person a login on the [Accounts page](#/people), and tick Jellyfin and Seerr.
2. They open the address of Seerr and sign in with their Jellyfin name.
3. Their requests wait for your yes. Press **Yes** or **No** in the widget on your [Status page](page:), or open **Requests** in Seerr.
To skip that for somebody, open **Users**, click the person, then **Permissions**, and tick **Auto-Approve**.
## Put it on the phone like an app
1. Open the address of Seerr in the browser of the phone.
2. **iPhone:** press the share button, then **Add to Home Screen**. **Android:** press the three dots, then **Add to Home screen** or **Install app**.
# Do more with it
## E-mail when something has arrived
Fill in **Outgoing e-mail** in the [settings](page:settings) of OneClickarr once. Each person can then switch it on under their picture, **Settings**, **Notifications**.
## With Plex or Emby
OneClickarr connects Seerr to the media server you have. With Emby, sign in with your app login. With Plex, link [Plex](guide:plex) to your account first, then sign in to Seerr with your Plex account. If you have more than one, Jellyfin comes first.
## Find something to watch
- **Discover** shows what is popular now and what comes out soon.
- Under **Movies** and **Series**, the button **Filters** helps you to pick by kind, year and rating.
- A green mark means that you have it already. Click it, then **Play**, and Jellyfin opens.
- **Add to watchlist** keeps a title for later without asking for it.
## Ask for a few seasons only
Press **Request** on a show and switch on only the seasons you want. You can ask for the others later.
## So nobody fills your disk
1. Open **Users** and click **Edit** next to a person, or open **Settings**, then **Users**, for everybody.
2. Set **Movie Request Limit** and **Series Request Limit**, for example 5 every 7 days.
## When a video is broken
Anyone can open the title in Seerr and press **Report an Issue**, for example for wrong subtitles. You find it under **Issues**.
# When you need help
## If something goes wrong
- **"Failed" on a request.** Radarr or Sonarr did not answer. See whether both run, then press **Retry** on the request.
- **It is in Jellyfin, but Seerr does not know.** Seerr looks every few minutes. To hurry it up, open **Settings**, then **Jobs & Cache**, and run **Jellyfin Recently Added Scan**.
- **Somebody can't sign in.** They need the name and password of their Jellyfin account, not an e-mail address. Try the same login in Jellyfin.
- **Requests go through without your yes.** Take away **Auto-Approve** in the permissions of that person. Whoever runs the server is always approved.
## A request stays on "Requested"
Sonarr and Radarr need a site to search and an app to download with. The guides of [Prowlarr](guide:prowlarr) and [qBittorrent](guide:qbittorrent) or [SABnzbd](guide:sabnzbd) show how.
