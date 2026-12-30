# Start here
## What it does
There are dozens of versions of every film. The [TRaSH Guides](https://trash-guides.info/) are a well known set of advice on which ones look and sound good, and which are bad copies. Recyclarr puts this advice into Sonarr and Radarr, and keeps it fresh every night.
## What you find afterwards
Sonarr and Radarr have a new quality profile:
- **Full HD:** `WEB-1080p` in Sonarr, and `HD Bluray + WEB` in Radarr.
- **4K:** `WEB-2160p` in Sonarr, and `UHD Bluray + WEB` in Radarr.
It also set sensible smallest and largest sizes for every quality.
## Use it
- **New requests in Seerr** use it by themselves.
- **Something you add in Sonarr or Radarr:** choose the new profile at **Quality Profile**.
- **What you already have** stays as it is. To change it: open Radarr, **Movies**, **Select movies**, mark the ones you want, **Edit**, and choose the profile. Radarr then looks for better versions, which can mean many downloads.
## Good to know
- It has no page of its own.
- It never deletes your videos, and never deletes a profile you made.
- Don't change the new profile in Sonarr or Radarr. Your change would be gone the next night. Copy it, and change the copy.
# Do more with it
## Full HD or 4K?
Choose at **What do you want to watch?** in [its settings](page:app/recyclarr/settings). A film in Full HD takes about 8 to 15 GB, and in 4K about 20 to 60 GB. 4K only makes sense when your TV can show it.
## The widget on your Status page
It shows when Recyclarr looked last and what was new. **Look for new advice** does it at once.
# When you need help
## If something goes wrong
- **"The last look did not work".** It could not reach github.com, where the advice is kept, or Sonarr was off. It tries again the next night, or press **Look for new advice**.
- **Nothing is found any more.** 4K versions of old shows often don't exist. Give those the Full HD profile.
