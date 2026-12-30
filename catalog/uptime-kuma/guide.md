# Start here
## What it does
Uptime Kuma asks all your apps every minute whether they are still there. When one stops, you get a message.
## First look
[Open Uptime Kuma](app:/) and sign in with your app login. It watches all your apps already, and each app you install later is added by itself. Your apps also show up on the Status page here, with a green bar for each time they answered.
## What the colors mean
- **Green:** it answers.
- **Yellow:** it did not answer once, and is asked again.
- **Red:** it did not answer several times in a row.
Each small bar is one check. Point at it to see the time.
## Get a message when something stops
Install [ntfy](guide:ntfy) and [connect your phone](#/settings/alerts/phone). OneClickarr connects the two.
## Good to know
If the whole computer goes off, this app goes off too and can't tell you.
# Do more with it
## Watch something else
1. Press **Add New Monitor**. Keep **HTTP(s)** and type a name.
2. Type the address, for example of your own website, and press **Save**.

You can pause or delete what you do not want to watch. OneClickarr does not add it again.
## Fewer false alarms
Open a monitor and click **Edit**. With **Retries** at 3, it has to fail three times before you hear about it. **Heartbeat Interval** says how many seconds are between two checks. 60 is fine for home.
## Watch more than websites
- **Ping** checks whether a device is on, for example a printer or a NAS.
- **TCP Port** checks whether a program answers.
- For your own website, **Certificate Expiry Notification** warns you before the lock runs out.
## A page for others
Under **Status Pages** you can make a page that shows only what you choose. It needs no password.
# When you need help
## If something goes wrong
- **Red, but the app works.** Open the monitor and read the message below the chart. Compare the address with the one you use in the browser.
- **Everything is red at once.** Usually the network was away for a moment, or the computer was very busy.
- **You restart things on purpose.** Use **Maintenance**, or press **Pause** first, so nobody gets a message.
