# Start here
OneClickarr can tell you when something needs you, so you don't have to look at this page every day. Open [Settings, Messages](#/settings/alerts).
## Pick where the messages go

Pick one or more:

- **Your own ntfy.** Install [ntfy](guide:ntfy) from the App store and the app ntfy on your phone. Nothing leaves your home. To get messages away from home, your phone needs Tailscale.
- **The free service ntfy.sh.** Nothing to install on this server, and it works everywhere.
- **Discord.** In your own Discord server, open the settings of a channel, then **Integrations**, **Webhooks**, **New webhook**, and press **Copy webhook URL**. Paste it on the page.
- **E-mail.** Works after you typed your mail account under [Outgoing e-mail](#/settings/mail).

Then press **Send a test**. The page says for each one whether it was sent.
## Connect your phone to ntfy

Below the switches is a card with three steps:

1. **Get the app** ntfy from the app store of your phone.
2. **Follow the topic.** On Android, scan the code with the app or the camera. On an iPhone, open this page on the phone, then copy the address and the topic into the app, one after the other.
3. **Send a test**, and press **It arrived** when the phone rings. If it does not, the page tells you what to look at.

The topic is long and random, because it works like a password: whoever knows it can read the messages. If somebody saw it, press **Make a new topic** and type your OneClickarr password. The new one is random again. Your apps follow by themselves, only your phone has to be told.
## You had ntfy before

OneClickarr finds your topic by itself and uses it, so your phone needs nothing new. See [What you already have](#/guides/already/your-own-ntfy).
## What you are told

With [Uptime Kuma](guide:uptime-kuma) installed, that one tells your ntfy when an app stops, because it looks every minute. OneClickarr then keeps quiet about the same thing, and takes over again if Uptime Kuma itself stops. There is a switch for it.

You had Uptime Kuma or Scrutiny before OneClickarr? When one of them tells you about something, OneClickarr stays quiet about it too. It only reads what they saw. And when you stop one of your own containers, you get no message, because you know that already.

An app that stopped working, a disk that is almost full, a failing drive or RAID, a NAS that does not answer, an update or backup that did not work, a power cut, and a report from your family. Each has a switch.

Before OneClickarr says that something is wrong, it looks at least three times over four minutes. So a restart or a short hiccup gives no message. When it works again, you get one message about that too. What you stop yourself is never reported.
# More about it
## Quiet hours

With this on, messages wait until the morning and come as one. Two things are always told at once: a failing disk and a power cut.
## Weekly report

One message a week: what works, how much room is left, what was updated, and how old your backup is. Press **Show me this week** to see one now.
# When you need help
## If something goes wrong
- **The test says it was sent, but nothing arrives.** Look in the spam folder for e-mail. For ntfy, scan the code again, because the phone may follow an old topic.
- **Messages come late on an Android phone.** Allow the app ntfy to run without battery optimization.
- **Too many messages.** Switch off the kinds you do not need, one by one.
- **E-mail says that the password is wrong.** Gmail, Yahoo and iCloud want an app password, which you make in the security settings of your account there.
## More about messages
- [Discord: how a webhook works](https://support.discord.com/hc/en-us/articles/228383668-Using-Webhooks)
- [ntfy: help for the phone app](https://docs.ntfy.sh/subscribe/phone/)
