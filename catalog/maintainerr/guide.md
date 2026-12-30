# Start here
## What it does
Maintainerr finds movies and shows that nobody watches any more, and can delete them to make room. It only does what your own rules say. What goes soon shows up in the widget on your [Status page](page:), with a **Keep** button.
## Please read this first
Maintainerr can delete movies and shows. It only does so for rules you make yourself. Start with a rule that deletes nothing:
## Your first rule
1. [Open Maintainerr](app:/rules). Your media server, Sonarr, Radarr and Seerr are connected already.
2. Press **New Rule** and type a name, for example "Nobody watched this". Pick **Movies** as the library.
3. Set the action to **Do nothing** and **Take action after days** to `30`.
4. Under **Rules**, pick **Jellyfin - Date added** as the first value, **Before** as the action, and **Amount of days** as the second value. Type `180`.
5. Add a second rule below it: **Jellyfin - Times viewed**, **Equals**, **Number**, `0`.
6. Press **Save**, then **Run Rules**. The movies that fit show up under **Collections**.
## Switch deleting on
1. Look through the list. Is there a movie in it that you want to keep? Click it and exclude it.
2. When the list is right, open the rule and change the action to **Delete**.
From then on, each movie waits 30 days in the list before it goes. If somebody watches it in that time, it stays.
## Good to know
- What it deletes is gone. There is no trash can.
- It has no password. Everyone in your home network can open it.
# Do more with it
## Ideas for good rules
- **Old and never watched:** added more than 180 days ago, viewed 0 times. This is the safest one to start with.
- **Watched by everyone who asked:** use the values of Seerr, so that the person who asked for it has seen it.
- **Not watched for a long time:** last viewed more than 365 days ago.
Two rules joined with **AND** must both be true. With **OR**, one is enough. If you are not sure, take **AND**.
## Warn your family first
A rule can show its titles in Jellyfin as a collection, for example with the name "Leaving soon". Switch that on in the rule, and everyone sees what will go and can still watch it.
## Never delete these
Open a movie in Maintainerr, press the button to exclude it, and choose whether that counts for one rule or for all of them.
# When you need help
## If something goes wrong
- **The rule finds nothing.** Use fewer conditions, press **Run Rules**, and add them back one by one.
- **The rule finds too much.** Leave the action on **Do nothing** and look at the list for a week.
- **It was deleted, but comes back.** Somebody asked for it again in Seerr, or it is still monitored in Radarr or Sonarr.
