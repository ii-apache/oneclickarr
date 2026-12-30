OneClickarr starts small, so your server's strength goes to your apps. What it can do grows with the apps you add.

You see all of it in the App store, under [More for OneClickarr](#/store/features): what you have, and what comes with which app.

## Widgets on the Status page

- **Coming up** comes with Sonarr, Radarr or Lidarr: what airs or comes out in the next two weeks.
- **Downloads** comes with SABnzbd or qBittorrent: what is on its way, and how long it takes.
- **Requests** comes with Seerr: what your family asks for. Press **Yes** or **No** right there.
- **Watching now** comes with Jellyfin, Emby or Plex.
- **Uptime Kuma, Scrutiny, AdGuard Home, Tautulli, Jellystat, Portainer, ntfy, Watchtower and Diun** each bring a widget with their own numbers.

A widget is only there when it has something to tell. You don't want one? Press **Edit & Arrange**, then the x on the widget. **Add a widget** brings it back.

## New places

- **Accounts** is always in the menu. It fills up with the first app that has logins, such as Jellyfin.
- **Backups** appears with your first app.
- **An address for away from home** appears on every app with Tailscale.
- **Easy addresses** come with AdGuard Home, and **names with a lock** with Nginx Proxy Manager.

## Apps take over jobs

Some apps do a job better than OneClickarr could, so it hands the job over:

- **Nginx Proxy Manager** leads the easy addresses to your apps, and gives Vaultwarden its lock.
- **Uptime Kuma** tells your phone when an app stops, because it looks every minute.
- **ntfy** brings the messages, also those of the other apps.
- **Watchtower** updates containers that OneClickarr did not install.

Remove one of them, and OneClickarr does the job itself again.

## What runs, and when

- OneClickarr itself is two small containers.
- **The Status page is live.** An app that stops shows up within a moment, and downloads and numbers move by themselves. Your apps are only asked while the page is open, and a big library is asked less often. You can switch this off in [Settings](#/settings/general).
- **Files** only runs while you use the Files page, and for ten minutes after.
- **Backups** only run while a copy is made.
- **The page for your family** and the **UPS** have a container of their own, if you switch them on.

## How apps connect

Only apps that have a use for each other are connected. SABnzbd is connected with Sonarr, because Sonarr sends it what to download. It is not connected with Kavita, because the two have nothing to do with each other.

Each app has a list on its page, **Works together with**. It shows which connections are made. There is nothing to type, and the order in which you install them does not matter.

- **Connected** means that OneClickarr made the connection and the app accepted it.
- **Goes on by itself later** means that something is missing first, for example the first sign-in to Plex.
- **Did not work** comes with a reason at the top of the page. OneClickarr tries again by itself. You can also press **Fix it**.
