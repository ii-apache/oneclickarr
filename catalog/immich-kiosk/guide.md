# Start here
## What it does
Your photos as a slideshow on a tablet, a TV or an old laptop. OneClickarr has connected it to [Immich](guide:immich), so there is nothing to type.
## Show it on a screen
1. On the tablet or TV, open the browser and type the address you see when Immich Kiosk is open here.
2. Press the menu button of the browser and pick full screen or **Add to Home Screen**.
3. On a tablet, switch off the automatic screen lock.
## Good to know
The slideshow has no password. Everyone in your home network can open it.
# Do more with it
## Only one album
1. Open the album in Immich. The last part of the address is a long code.
2. Add it to the address of the slideshow like this: `?album=CODE`
## Change how it looks
Add these to the address of the slideshow. The first one starts with `?`, and all others with `&`:
- `duration=30` shows each photo for 30 seconds.
- `album=CODE` shows one album.
- `person=CODE` shows photos of one person. The code is in the address when you open the person in Immich. `person=all` shows everyone who has a name.
So `?album=CODE&duration=30` shows one album, with 30 seconds for each photo.
## A tablet as a picture frame
Leave it on the charger and set the brightness low. On Android, the app **Fully Kiosk Browser** keeps the page open and switches the screen off at night.
# When you need help
## If something goes wrong
- **No photos.** Open Immich and see whether it works. Then press **Fix it** behind the three dots on [its page](page:app/immich-kiosk).
- **Private photos show up.** Put them in the archive in Immich, or show only an album that you picked yourself.
- **It stops after a while.** The tablet goes to sleep. Switch that off in its settings for the display.
