# Start here
## What it does
SABnzbd downloads from Usenet, a large and fast store of files that needs an account. Sonarr, Radarr and Lidarr hand their downloads to it, so you rarely have to open it.
## What you need
Usenet needs two accounts. Both are paid, but cheap:
1. A **provider**, which stores the files. Pick one on the [Compare page](page:choose/usenet).
2. An **indexer**, which finds them. Pick one [here](page:choose/indexer) and add it in [Prowlarr](guide:prowlarr).
## Add your provider
1. Your provider sent you a welcome mail with a server name, a username and a password.
2. Open the [Settings](page:app/sabnzbd/settings) of SABnzbd here, type them in and press Save.
OneClickarr uses the secure connection for you. Under **Advanced settings** you can raise the number of connections to what your provider allows.
## Check that it works
1. [Open SABnzbd](app:/sabnzbd/config/server/) and sign in with your app login.
2. Click **Test Server**. It should say that the connection works.
From now on Sonarr, Radarr and Lidarr send their downloads here.
## Do you need a VPN for this?
Not really. The connection to your provider is secret already, and nobody downloads from you. If you have [Gluetun VPN](guide:vpn), SABnzbd uses it too. You can switch that off in its settings to get more speed.
# Do more with it
## What you see on the page
- **Queue** at the top is what is downloading now. Drag to change the order.
- **History** below is what is done, and what went wrong.
- The **pause** button at the top stops everything. The arrow next to it pauses for some minutes only.
- The box next to it limits the speed, so others can use the internet too.
## What happens to a download
SABnzbd gets hundreds of small pieces, checks them, repairs what is damaged, and unpacks the result. Then Sonarr or Radarr gives the file its proper name and files it. That is why a download at 100% is not in Jellyfin yet.
## A second provider for missing pieces
Some old files are not complete at one provider. A second one from another company helps. Many sell a **block**: you pay once for some gigabytes, and they last until they are used up.
1. In SABnzbd, click the gear, then **Servers**, then **Add Server**.
2. Type what the second provider sent you.
3. Set **Priority** to 1. SABnzbd then only asks it for what the first one does not have.
## Get more speed
- Let it download to an SSD first, when your movies are on a NAS or a hard disk: [Settings, Download to a fast drive first](#/settings/downloads/fast).
- Raise the number of connections to what your provider allows. More than that gives errors.
- Take the server that is nearest to you, for example the one with **eu** or **us** in its name.
- Without the VPN it is often faster, and still private.
# When you need help
## If something goes wrong
- **"Missing articles", or a download is aborted.** Parts of it are gone from your provider. Sonarr and Radarr look for another one by themselves.
- **"Authentication failed".** Copy the username and password from the mail of your provider again. They are often not the ones you use on its website.
- **"Too many connections".** Lower the number of connections in the [Settings](page:app/sabnzbd/settings) here.
- **It stands still at "Paused".** The disk is nearly full. Make room, then press play.
- **A download asks for a password.** Such downloads are almost always fake. Delete them.
