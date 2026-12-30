# Start here
## What it does
Some sites show a page that checks whether you are a person. FlareSolverr opens such pages with a real browser, so Prowlarr can get in. It has no page of its own.
## Use it
1. Open Prowlarr, click **Indexers**, and click the site that is blocked.
2. Type `flaresolverr` in the field **Tags** and press Enter.
3. Press **Test**, then **Save**.
Only do this for sites that need it, because it is slower.
## Is it working?
Open [its log](page:app/flaresolverr/log) while you test a site in Prowlarr. "Challenge solved" means that it got in. The first try can take a minute.
## Good to know
- It uses about 500 MB of memory.
- It does not work for every site, because these checks change all the time. If a site stays blocked, try another one.
# Do more with it
## Take it away from a site
Open the site in Prowlarr, remove the tag, press **Test** and **Save**. Try this now and then, because some sites stop checking after a while.
# When you need help
## If something goes wrong
- **"Timeout" or "Error solving the challenge".** The site changed its check. Update FlareSolverr here. If that does not help, wait some weeks or use another site.
- **Challenge solved, but Prowlarr still says blocked.** The site wants to see the same address both times. Try without a VPN in Prowlarr, or pick another site.
- **The computer gets slow.** Each check starts a whole browser. Use the tag only where it is needed.
