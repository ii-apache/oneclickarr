# Start here
## What it does
ntfy brings messages from this server to your phone: a new episode is there, a drive is failing, an update is ready. On the [Status page](page:), the bell at the top shows them all.
## On your phone
The easiest way is on the page [Connect your phone](#/settings/alerts/phone). It has a code for your camera and three steps with a button to copy each part. In short:
1. Install the app **ntfy** from the app store of your phone.
2. Let the phone follow your topic: scan the code on that page. On an iPhone, open the page there and copy the address and the topic into the app.
3. Press **Send a test**. Your phone rings.
## What is a topic?
A topic is like the frequency of a radio. Your apps send on it, and every phone that is tuned to the same one hears them.

Yours looks like `oneclickarr-` with some groups of random letters behind it. That is on purpose: whoever knows the topic can read the messages and send some, so it works like a password. Nobody can guess this one. Don't show it in pictures, and give it only to people who should get the same messages.

You never have to type it. The page [Connect your phone](#/settings/alerts/phone) has it to scan or to copy.
## Good to know
- Away from home, messages arrive once your phone can reach this computer, for example with [Tailscale](guide:tailscale).
- On an iPhone, a small signal goes through ntfy.sh, because Apple wants it that way. The text of the message does not.
- Everyone in your home network can read the topics, so do not send secrets.
# Do more with it
## Get a new topic
Did somebody see it who should not have it? Press **Make a new topic** on the same page and type your OneClickarr password. The new one is random again, and all your apps get it by themselves. Then follow the new one on your phone, and remove the old one there.
## What sends messages?
OneClickarr connects all of these for you, also when you install them later. [Settings, Messages](#/settings/alerts) lists yours and can send a test from each one.
- **Sonarr, Radarr and Lidarr** when something new has arrived, and when something is wrong.
- **Prowlarr** when a site to search has a problem.
- **Seerr** when somebody asks for a movie or show, and when it is there.
- **Uptime Kuma** when an app stops, and when it is back.
- **Scrutiny** when a drive fails.
- **Speedtest Tracker** when your internet is slow, and **CrowdSec** about attackers it locked out.
- **Dozzle** when an app has a serious problem, and **Cleanuparr** when it removed a stuck download.
- **Maintainerr** when something is about to be cleaned up.
- **Diun** and **Watchtower** about updates.

The bell at the top of the [Status page](page:) shows all of them, also when your phone is off.
## More topics of your own
You can use more of them, for example one for the washing machine. You do not have to create it: follow it on the phone, and it is there. Pick a long name that a guest could not guess, such as `laundry-` with some random letters behind it.
## Peace at night
- In the phone app, hold a topic to mute it for some hours or for good.
- For the messages of OneClickarr, use [quiet hours](#/settings/alerts).
## Send your own messages
Any computer in your home can send one with a single line. Put the address of ntfy and your topic in it:
`curl -d "The laundry is done" http://my-server:8083/laundry-x7k2m9`
# When you need help
## If something goes wrong
- **Messages come late on Android.** Open the settings of the app and allow it to run without battery optimization. For your own server, **Instant delivery** has to be on.
- **Nothing arrives.** The phone may still follow an old topic. Open [Connect your phone](#/settings/alerts/phone), scan the code again, and remove the old topic in the app.
- **It works at home only.** Then all is well. Away from home the phone needs [Tailscale](guide:tailscale).
