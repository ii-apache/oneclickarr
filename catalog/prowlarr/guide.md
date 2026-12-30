# Start here
## What it does
Prowlarr keeps the list of sites to search, called **indexers**. You add each site once, and Sonarr, Radarr and Lidarr get it by themselves.
## Your first site is there
**Internet Archive** is added already: it is free, needs no account, and everything on it is there for you to use. To add another one:
1. [Open Prowlarr](app:/) and sign in with your app login.
2. Click **Indexers**, then **Add Indexer**.
3. Search for a name and click it. Press **Test**. When the button turns green, press **Save**.
## Sites for Usenet
Usenet indexers need an account. Most have a free trial, and a year costs about as much as one cinema ticket.
1. Pick one on the [Compare page](page:choose/indexer) and make an account there.
2. On their website, find your **API key**. It is usually under **Profile** or **API**.
3. In Prowlarr, press **Add Indexer**, search for the name, paste the key, press **Test** and **Save**.
## Try it
Click **Search** on the left and type something. If Prowlarr finds it, Sonarr and Radarr can too.
# Do more with it
## Which site to pick
The list shows for each site how you get in:
- **Public** needs no account. Easy to start with, but there is more junk.
- **Semi-Private** needs a free account.
- **Private** needs an invitation, and you have to share back what you download.
Two or three good ones are enough. More sites make every search slower.
## See how a site is doing
- The widget on your [Status page](page:) lists your sites. **Test all** checks them at once.
- **Indexers** shows a red mark when a site does not answer. Prowlarr tries it again later by itself.
- **Stats** on the left shows how many searches a site got and how often it failed.
- **History** shows every single search.
## Keep one site away from an app
A site that only has books is of no use for Sonarr. Prowlarr knows what each site has, and gives every app only the ones that fit. To check, open Sonarr, then **Settings**, then **Indexers**.
## How many searches you have
Usenet sites count your searches. A free account often allows only a few per day, which Sonarr uses up quickly. If searches stop working in the afternoon, that is the usual reason. A paid account solves it.
# When you need help
## If something goes wrong
- **The test of a site fails.** Open its website in your browser. If it does not open there either, the site is down or has moved. Try another one.
- **"API key" is mentioned.** Copy the key from the website again, without a space in front or behind.
- **Sonarr or Radarr does not have the site.** Open **Settings**, then **Apps**, and press **Sync App Indexers**.
- **A search finds nothing at all.** Try a very well-known title first. If that works, the site just does not have the other one.
## "Blocked by Cloudflare"
Some sites check whether you are a person. Install [FlareSolverr](guide:flaresolverr), then open the site in Prowlarr and add the tag `flaresolverr`.
