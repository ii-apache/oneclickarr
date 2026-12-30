# Start here
## What it does
It updates containers that you started yourself, outside OneClickarr. Every night at 4 it looks for new versions and installs them.
It leaves the apps from OneClickarr alone. Those update under [Settings, Updates](#/settings/updates), which saves a copy first and goes back if the new version does not start.
## Do you need it?
Only if you have such containers. If not, you can remove it.
## See what it did
Open [its log](page:app/watchtower/log). Each night has one line that says how many containers it looked at, how many it updated, and how many failed.
## Good to know
A new version sometimes brings a problem, and Watchtower has no way back. [Diun](guide:diun) only tells you about updates and lets you decide.
# Do more with it
## Leave one container out
Give it the label `com.centurylinklabs.watchtower.enable=false`.
## Do not use two at once
You had a Watchtower before OneClickarr? Then keep that one. OneClickarr finds it and [leaves the updates to it](#/settings/already/own_updates).

If another program already updates your own containers, use only one of the two. Otherwise they get in each other's way.
# When you need help
## If something goes wrong
- **A container broke after an update.** Go back by writing the older version behind its name, for example `:2.4` instead of `:latest`, and start it again. Then leave it out as shown above.
- **A container is never updated.** It may have a fixed version, or an image you built yourself. Watchtower only looks at names it can download.
