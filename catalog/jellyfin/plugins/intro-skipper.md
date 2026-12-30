## What it does
A button **Skip Intro** shows up when the opening of a show begins. One press, and the episode goes on.
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
   Anyone who is watching at that moment has to press play again.
## Let it find the intros
It listens to your shows and finds the music they have in common. It does that at night by itself. To start right away:
1. [Open Jellyfin](app:/web/#/dashboard/tasks) and go to **Dashboard**, then **Scheduled Tasks**.
2. Find **Detect and Analyze Media Segments** and press the play button next to it. A large library can take a few hours.
## Choose what the button does
1. In Jellyfin, click your picture at the top right, then **Playback**.
2. Under **Media Segment Actions**, set **Intro** to **Ask to Skip** for a button, or to **Skip** to jump over it without asking. Each person can choose this for themselves.
## See what it found
Play an episode in the browser and wait for the intro. If the button shows up there, everything on the server is right.
## Skip the end too
It also finds the credits. Under the same **Media Segment Actions**, set **Outro**. The next episode then starts sooner.
## No button?
- It needs at least two episodes of the same season to compare.
- Some TV apps do not show the button yet. Try it in the browser first.
## If something goes wrong
- **It skips the wrong part.** Set **Intro** to **Ask to Skip**, so that you decide.
- **It never finds a show.** Some shows have no music at the start, or a new one in each episode.
- **The computer is busy for hours.** It listens to every episode once. After that it only looks at new ones.
