## What it does
Many files carry their subtitles inside. Jellyfin takes them out when you press play, which can take a while. This plugin does it beforehand.
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
## Switch it on
1. [Open Jellyfin](app:/web/#/dashboard/plugins), go to **Dashboard**, then **Plugins**, and click **Subtitle Extract**.
2. Tick the box that extracts subtitles during the library scan and press **Save**.
The first scan after this takes longer than usual.
## Do you need it?
Yes, if subtitles only show up after half a minute, or if a movie stops shortly when you switch them on. Large files in 4K profit the most.
## If something goes wrong
- **The disk fills up.** The subtitles are small, but Jellyfin keeps them for every video. A few GB for a very large library is normal.
- **There is still a wait.** Picture subtitles from discs have to be drawn into the video. A text subtitle, for example from [Bazarr](guide:bazarr), is much faster.
