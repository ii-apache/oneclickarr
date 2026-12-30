# Start here
## What it does
Navidrome plays your own music, in the browser and on your phone, like a streaming service that belongs to you.
## First look
1. Put your music in the Music folder. One folder per artist and one per album works best: `Music/Artist/Album/01 Song.mp3`.
2. [Open Navidrome](app:/) and sign in with your app login.
3. New songs show up within an hour. To hurry it up, click the small pulse icon at the top right and press the quick scan button.
## Listen on your phone
Navidrome works with apps that speak **Subsonic**:
- **iPhone:** Arpeggi, Amperfy or play:Sub.
- **Android:** Symfonium, Tempo or Substreamer.
1. In the app, add a server of the kind Subsonic or Navidrome.
2. Type the address you see when Navidrome is open in your browser, and your app login.
## Give your family their own account
The easiest way is the [Accounts page](#/people). It makes the login here and in your other apps at once.
# Do more with it
## Playlists
- Click the plus next to a song or album to put it in a playlist. A playlist can be public, so your family sees it too.
- A playlist file that ends in `.m3u` in your Music folder is added by itself.
## Favorites and stars
Click the heart for a favorite, or give stars. Phone apps show the same ones, and many can keep your favorites on the phone for listening without internet.
## Save data on the road
Most phone apps have a setting for the quality with mobile data. 128 or 192 kbps sounds fine with headphones and needs only a fifth of the data.
## Next steps
- Artist photos and lyrics: [plugins](page:app/navidrome/plugins).
- New albums by themselves: [Lidarr](guide:lidarr).
# When you need help
## If something goes wrong
- **One album is split into several.** The tags inside the files are different. All songs need the same **Album Artist** and album name. The free program [MusicBrainz Picard](https://picard.musicbrainz.org) repairs that.
- **Songs have no name or a wrong one.** Navidrome reads the tags, not the name of the file. Repair them with Picard as well.
- **A new song does not show up.** Press the scan button as shown above. If it still is missing, look whether the format is unusual.
- **The phone app does not sign in.** Type the address with `http://` in front and the number at the end, and nothing behind it.
