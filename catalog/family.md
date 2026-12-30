# Start here
Your family gets a simple page of its own. It shows whether everything works, opens their apps, and explains how to set up a phone or a TV. They can't see or change anything of your server there.
## Switch it on

1. Add the people on the [Accounts page](#/people), if you have not done that yet.
2. Press **Family page** next to a name. The first time, it asks whether to switch the page on.
3. Point the camera of their phone at the code, or copy the link and send it.

The link works like a key and is only for that person. They open it once, and their phone remembers it. When a link got into the wrong hands, press **New link**, and the old one stops at once.
## What they can do there

- **Open their apps.** They are named after what they are for and sorted that way: watch, listen, read, photos and files. "Movies and shows" says more to most people than "Jellyfin".
- **See whether everything works.** This is the same check that you see on the Status page.
- **Set up a phone, TV or computer.** They pick the device they have in front of them. The next page lists everything that can be on it, with the steps, the address and their username ready to copy.
- **Say that something does not work.** They pick where and what. You get a message with their name, and it waits on your Status page, with a **Fix it** button.

With the plugin [Moonfin](#/guides/plugin/jellyfin/moonfin) in Jellyfin, the page asks them to install the Moonfin app first, because it is the nicest way to watch.
# More about it
## The news line

In [Settings, Family page](#/settings/family) you can write one line that everybody sees at the top, such as "The server is off on Saturday morning".
## Away from home

The page and the apps work on your home network. For somewhere else, they need [Tailscale](guide:tailscale) on their device. Press **At their home** next to their name on the [Accounts page](#/people), and OneClickarr writes them a message with every step and the right link. Once you have an invitation, their page shows the steps too, under **Use it at your own home**.
# When you need help
## If something goes wrong
- **The link does not open.** Their phone has to be in your Wi-Fi, not on mobile data. For away from home, see above.
- **"This link is not valid".** You made a new one since then. Send them the latest.
- **The code can't be scanned.** Make the window larger, or copy the link and send it.
