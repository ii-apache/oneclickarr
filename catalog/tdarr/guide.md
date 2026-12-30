# Start here
## What it does
Older films are often stored in a format called H.264. A newer one, H.265, looks the same and needs about half the room. Tdarr turns one into the other, one video at a time, while the computer has nothing better to do.
## Please read this first
Tdarr **replaces** your video with the smaller one. The old one is gone, and that can't be undone. That's why it waits until you press **Start**.

Before a video is replaced, the new one is checked: it has to be as long as the old one, with every sound track and all subtitles, and clearly smaller. If anything is missing, the old one stays.
## Start it
1. Go to your [Status page](page:). The widget of Tdarr says **Rests**.
2. Press **Start**. It looks through your movies and shows, and then begins.
3. Press **Pause** at any time. It finishes the video it works on and stops.

The widget shows how much room you saved and how many videos wait.
## What it leaves alone
- Videos that are already small or in a new format.
- Videos in HDR or Dolby Vision, because their colors could suffer.
- Films that are **still being shared** by [qBittorrent](page:app/qbittorrent). They lie on the disk only once, and changing them would need more room and not less.
- Everything that is not a film or a show.
# Do more with it
## How long does it take?
On an ordinary processor, a film takes one to several hours. A big collection can take weeks. That's fine: everything else on your computer goes first, so films keep playing.

If you hear the fan at night, choose **All day** in [its settings](page:app/tdarr/settings). If it's too loud during the day, choose **Only at night**.
## Same look, or smaller?
**The same to the eye** is right for most people. **A little softer** saves more room and is good for shows you only watch once. A change counts for videos that come later, not for the ones that are done.
# When you need help
## If something goes wrong
- **"Stopped, because the disk has less than 20 GB free."** Tdarr needs room to work in. [See what takes up space](page:space), then press **Start** again.
- **A video could not be made smaller.** The old one is still there. Press **Try again** in the widget. If it fails again, the file itself is probably damaged.
- **An old TV can't play the new films.** Jellyfin then turns them back while you watch, which needs a stronger computer. Press **Pause** if that happens often.
