## What it does
You look for a missing subtitle right on the page of a movie, without leaving Jellyfin.
## Before you start
You need a free account at [opensubtitles.com](https://www.opensubtitles.com). Choose a username and password there and confirm the mail they send. If you already use [Bazarr](guide:bazarr), you do not need this plugin.
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
## Give it your account
1. [Open Jellyfin](app:/web/#/dashboard/plugins), go to **Dashboard**, then **Plugins**, and click **Open Subtitles**.
2. Type your username and password from opensubtitles.com and press **Save**.
## Use it
1. Open a movie, click the three dots, then **Edit subtitles**.
2. Pick your language and press the search button. Click the cloud next to the one you like.
## Let Jellyfin look by itself
1. In the Dashboard, open **Libraries**, click the three dots on a library, then **Manage library**.
2. Pick your languages at the subtitle downloads and tick **Open Subtitles**. Press **OK**.
New movies then get their subtitles during the scan.
## Good to know
The free account allows a limited number of downloads per day.
## If something goes wrong
- **"Login failed".** Use the username from opensubtitles.com, not the mail address. An account at the old site opensubtitles.org does not work.
- **It stops after some downloads.** The limit of the free account is reached. It goes on the next day.
- **The subtitle does not fit.** Try another one in the list. The one whose name looks most like the name of your file usually fits.
