# Start here
## What it does
Diun tells you when there is a new version of an app. It only tells you, and changes nothing. You decide when to update.
## Get the messages
Install [ntfy](guide:ntfy) and [connect your phone](#/settings/alerts/phone). OneClickarr has connected the two.

Every morning at 9, Diun looks for new versions and sends you a message for each one.
## Install an update
Open [Settings](page:settings) here and press **Update all**, or open one app and press **Update** there.
## Good to know
- The first morning stays silent, because Diun only learns what you have.
- Not every update is urgent. Once a month is fine for most people.
# Do more with it
## What a message says
It names the app, its version and when that came out. The name in front of the slash is the maker, so `jellyfin/jellyfin` is Jellyfin.
## Before a big update
When the first number changes, for example from 4 to 5, more is different than usual. Wait a week, read what is new on the website of the app, and make sure that you have a [backup](#/backups).
# When you need help
## If something goes wrong
- **No messages at all.** On most days there is nothing new. Look at [the log](page:app/diun/log): each morning it says how many it looked at.
- **"Too many requests" in the log.** The place where apps are kept allows only some questions per hour. It goes on the next day.
- **Messages come, but not on the phone.** Send a test as shown in the guide of [ntfy](guide:ntfy).
