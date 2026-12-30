Every guide here ends with **Where to get more help**, with the official pages for that app. This page says where to start when you are stuck.
## Try this first
1. **Wait two minutes.** After a start or an update, some apps need that long.
2. **Press Fix it.** It is behind the three dots of every app. It looks at the app, its folders and its links to the others, repairs what it can, and tells you what it found.
3. **Search here.** Press `/` on any page and type a word, such as "subtitles" or "password". The search box above the guides looks inside every guide.
4. **Look at the log.** Open the app here, then **Log**. The last lines often name the problem. Look for the words "error" or "failed".
5. **Go back.** Did it work yesterday? The [History](#/history) shows what changed since then, with an **Undo** button where there is a way back.
## Which app is it?
A movie passes through several hands. Look where it got stuck:
1. **Seerr:** was the wish approved?
2. **Radarr or Sonarr:** did they find something? Look under **Activity**.
3. **SABnzbd or qBittorrent:** is it downloading, or does it wait?
4. **Jellyfin:** is it in the folder, but not on the page? Then scan the library.
Open the guide of the app where it stops, and go to **If something goes wrong**.
## Ask other people
- **For one app,** use the links at the end of its guide. The people there know it best.
- **For movies and shows that arrive by themselves,** the [Servarr Wiki](https://wiki.servarr.com/) and the [TRaSH Guides](https://trash-guides.info/) explain Radarr, Sonarr and Prowlarr in every detail.
- **For home servers in general,** the community [r/selfhosted](https://www.reddit.com/r/selfhosted/) on Reddit is friendly to beginners.
- **For your NAS, router or VPN,** ask the company that made it. They have to help you.
## How to ask so that people can help
1. Say what you wanted to do, what you did, and what happened instead.
2. Say that the app runs in Docker, installed with OneClickarr on Linux, and which version it is. The version is on the page of the app here.
3. Copy the last 20 lines of the log.
4. **Take out what is private:** passwords, API keys, e-mail addresses, your internet address and the names of your folders.
Before you ask, search the forum for the words of the error. Somebody usually had it before you.
## Advice to be careful with
- **"Open this port in your router."** Do not do it for these apps. [Tailscale](guide:tailscale) does the same safely.
- **"Set the rights to 777."** That lets every program change your files. **Fix it** sets the right ones.
- **"Run this command as root."** Only if you understand what it does, and never one that starts with `rm`.
- **Commands with "docker compose".** OneClickarr writes those files itself, so a change by hand is lost at the next start. Use the settings here.
