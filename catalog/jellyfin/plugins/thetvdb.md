## What it does
Jellyfin gets the descriptions and the order of episodes for shows from TheTVDB. That helps with shows that the usual source knows badly.
## Do you need it?
Jellyfin already finds most shows. Add this one if some of your shows have missing episodes, a wrong order or no descriptions.
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
## Switch it on
1. [Open Jellyfin](app:/web/#/dashboard/libraries), go to **Dashboard**, then **Libraries**.
2. Click the three dots on **Shows**, then **Manage library**.
3. Tick **TheTVDB** in the lists for shows, seasons and episodes. Use the arrows to move it to the top.
4. Press **OK**, then click the three dots again, **Scan library**, and pick **Search for missing metadata**.
## If something goes wrong
- **The order of the episodes is different now.** TheTVDB counts some shows in another way. Change it back for one show with the three dots, then **Edit metadata**.
- **It does not know a show.** Look for it on [thetvdb.com](https://thetvdb.com). What is not there can't be found.
- **Everything is the same as before.** Is TheTVDB at the top of the lists? Then refresh again with **Search for missing metadata**.
