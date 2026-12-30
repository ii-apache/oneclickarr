# Start here
## What it does
Tailscale makes a private line between your phone and this computer. You can watch and listen on the road, and nothing is open to strangers. Every app of OneClickarr is reachable through it, and an app that you install later joins by itself.
Does this computer have Tailscale already? Then OneClickarr finds it and uses it. You install nothing here, and this page shows the address of every app right away. If you add Tailscale to the computer itself later, with the same account, OneClickarr switches to that one by itself.
## Set it up
1. Install Tailscale here and press **Sign in to Tailscale** on [its page](page:app/tailscale).
2. Sign in with a Google, Apple or Microsoft account. It makes a free Tailscale account if you have none. Then press **Connect**.
3. Come back to this page. It now lists the address of every app. With [easy addresses](#/guides/names), these are the same ones as at home, such as jellyfin.home, and the page shows the two steps that are left for them.
4. On the [Machines page](https://login.tailscale.com/admin/machines), click the three dots next to this computer, then **Disable key expiry**. Otherwise you have to sign in again after half a year.
## On your phone
1. Install the app **Tailscale** and sign in with the same account.
2. Open one of the addresses from this page in your phone's browser. Start with the one of OneClickarr: its Status page then leads to all the others.
3. Use the same addresses in apps such as Jellyfin or Immich. They work at home too, as long as Tailscale is on.
## Share with family
Open [Accounts](#/people) and press **At their home** next to a name. OneClickarr leads you through the invitation and writes the message for them. They see only this server, and nothing else of your home.
## Leave it on
On a phone, Tailscale can stay on all the time. It only carries what goes to your own devices, so the battery hardly notices. On an iPhone, **VPN On Demand** in the settings of the app switches it on by itself.
# Do more with it
## Names instead of numbers
With [easy addresses](#/guides/names/away-from-home), jellyfin.home also opens on the road. It takes two steps on the website of Tailscale, once. [The page of Tailscale](page:app/tailscale) shows them and puts a mark on each one that is done.
## Words you will see
- **Tailnet:** your own private network, with all your devices in it.
- **MagicDNS:** gives each device a name, so you do not need its number.
- **Relayed:** two devices do not find a direct way, so the data takes a detour. It stays secret, but it is slower.
- **Exit node:** a device through which another one goes to the internet. You do not need it for your apps.
## Watch movies on the road
The speed depends on how fast your internet at home can **send**. For a movie in 1080p, about 10 Mbit per second is enough. If it stops to load, choose a lower quality in the player.
## A lost phone
The widget on your [Status page](page:) shows which of your devices are online. To lock one out, open the [Machines page](https://login.tailscale.com/admin/machines), click the three dots next to the phone, and remove it. It can't get in any more.
# When you need help
## If something goes wrong
- **It worked for months and stopped.** The sign-in ran out. Sign in again, and switch **Disable key expiry** on for this computer.
- **It does not work in a hotel or at work.** Some networks block it. Try with mobile data.
- **Another VPN is on.** Phones allow only one at a time. Switch the other one off.
- **Slow.** At home, switch Tailscale off for a test. If it is much faster then, your devices are relayed. It often helps to switch on **UPnP** in the router.
## It does not open
- Is Tailscale switched on, on the phone? Its app shows a switch at the top.
- If only the names fail, open **Addresses with a number** on this page and use one of those. They work without any extra step.
