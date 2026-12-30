# Start here
## New here? Start with this
1. Open the [App store](page:store) and install **Jellyfin**. It turns this computer into your own streaming service.
2. Put a movie in your Movies folder, and it shows up in Jellyfin. The [Jellyfin guide](guide:jellyfin) shows how to name it and how to watch on your TV.
That is already a complete media server. Everything else is extra, and you can add it whenever you like.
## Let new movies and shows arrive by themselves
The easiest way is the [Movies and shows stack](#/stacks/movies). It installs everything below in one press and connects it.
1. **Seerr** is the page where you and your family ask for something.
2. **Radarr** looks after movies and **Sonarr** after shows.
3. **Prowlarr** knows the sites to search. This is the one that needs you: [add at least one site](guide:prowlarr).
4. **SABnzbd** or **qBittorrent** downloads. One is enough to start.
## Usenet or torrents?
- **Torrents** cost nothing, but others can see your address, so most people add a VPN for about 2 to 5 dollars a month. Install [qBittorrent](guide:qbittorrent) and choose [Gluetun VPN](guide:vpn) when it asks.
- **Usenet** is faster and more private, but needs a provider and an indexer, together about 5 dollars a month. Install [SABnzbd](guide:sabnzbd).
The [Compare page](page:choose/vpn) helps you choose.
## Your login
Almost every app uses the name and password you chose at the start, and the **Open** button signs you in. [Signing in](#/guides/signin) has more about it.
# Good to know
## What kind of computer do you need?
- **Almost any computer from the last ten years** is enough for movies at home, also an old laptop. It should have 4 GB of memory, or 8 GB for many apps.
- **It has to stay on**, or nobody can watch. A small computer uses 10 to 20 watts, which costs about 2 to 4 dollars a month.
- **A network cable** to the router is better than Wi-Fi, above all for 4K.
- **Linux, a NAS, a Raspberry Pi, Windows or a Mac:** all of them work. [Your computer](#/guides/systems) says what is different.
## Is it strong enough for one more app?
You don't have to guess. Before an app is installed, OneClickarr compares what it needs with what is free right now, with everything that already runs on this computer. If it doesn't fit, you see a warning with the numbers, and you decide.
## How much room do you need?
- A movie in good quality is 4 to 15 GB, and an hour of a show 1 to 4 GB.
- So 1 TB holds about 100 movies, or 300 hours of shows.
- Music, books and audiobooks are small. Photos depend on you: 1,000 pictures of a phone are about 4 GB.
The page [What works here](page:check) shows what your computer can do, such as making videos smaller with its graphics chip.

You can start with the disk you have, and [add another one later](#/guides/storage).
## A plan for the first week
1. **Day 1:** install Jellyfin, watch one movie on your TV.
2. **Day 2:** give your family their [own accounts](#/guides/people).
3. **Day 3:** add the rest of the [Movies and shows stack](#/stacks/movies).
4. **Day 4:** let it send you [messages](#/guides/alerts) when something needs you.
5. **Day 5:** set up a [backup](#/guides/backup).
Take your time. Each step works without the next one.
## Words you will see
- **App:** a program such as Jellyfin. It runs in a box of its own, called a container, and can't touch the rest of this computer.
- **Plugin:** a small extra inside an app, or next to it.
- **Port:** the number at the end of an address, such as 8096. Every app has its own.
- **Library:** a folder with movies, shows or music that an app shows.
- **Indexer:** a site that knows where to find downloads.
## Two things to keep safe
- **Never open ports in your router for these apps.** To watch away from home, use [Tailscale](guide:tailscale), which lets in only you.
- **Only download what you are allowed to.** The rules differ from country to country. A lot of great old movies, music and books are free for everyone, for example at the [Internet Archive](https://archive.org).
