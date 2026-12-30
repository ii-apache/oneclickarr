# Start here
## What it does
NZBGet downloads from Usenet. You had it before OneClickarr, so it stays exactly the way you made it.
## Sign in once
1. Open the [Settings](page:app/nzbget/settings) of NZBGet here.
2. Type the name and the password that NZBGet asks for, and press **Save**. If you never changed them, they are `nzbget` and `tegbzn6789`.
## What OneClickarr does with it
- Its downloads are on your [Status page](#/), with the time they still need.
- Sonarr, Radarr, Lidarr, Prowlarr and Bindery can send their downloads to it, when they are looked after by OneClickarr and see the same downloads folder.
- **Room for downloads** and **Speed of downloads** in the [settings](#/settings/downloads) work for it too.
Nothing else in NZBGet is changed.
# When you need help
## If something goes wrong
- **"They do not see the same folder".** NZBGet and the other app must both have the folder with your downloads, under the same path. The message shows which folder is missing.
- **"Category does not exist".** Sonarr wants a category called `tv`, Radarr one called `movies` and Lidarr one called `music`. Add them in NZBGet under **Settings**, then **Categories**, and press **Connect** in the menu of NZBGet here.
- **It asks for the login again and again.** The password was changed in NZBGet. Type the new one in its settings here.
