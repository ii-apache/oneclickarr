# Start here
## What it does
AdGuard Home is like a phone book for your home network. When a device asks for the address of a known ad company, it gets no answer. So most ads are gone on every device, also on a TV, and nothing has to be installed there.
## Try it on one device
1. [Open AdGuard Home](app:/) and sign in with your app login.
2. On your phone, open the settings of your Wi-Fi network and look for **DNS**. Set it to **Manual** and type the address of this computer, without the number at the end.
3. Open a few websites. They now show up under **Query Log** in AdGuard Home.
## Then for the whole house
1. Open the page of your router. Its address is often printed on the bottom of the box.
2. Look for **DNS** in the settings for the internet or for DHCP. Type the address of this computer.
3. Switch your devices off and on again, so they notice.
## Is it working?
1. Open the page of AdGuard Home and look at the front page. The number of questions goes up when you open a website.
2. Every device that uses it is in the list of clients below.
3. Open a news website you know. Most of the ads are gone. Empty places can stay, because AdGuard Home can't tidy up inside a page.
## Good to know
- This computer has to stay on. Without it, the devices that use it have no internet. A laptop is only good for trying it out.
- Give this computer a fixed address in your router first.
- Block more with [plugins](page:app/adguard/plugins).
# Do more with it
## Rules for the children's tablet
1. Open **Settings**, then **Client settings**, and add the device as a persistent client. Its address is in the list on the front page.
2. Take away the tick for the global settings, and switch on the parental control and the safe search for this device.
3. Under **Blocked services** you can close YouTube, TikTok, games and many more, also only at certain hours.
## What it can't block
- Ads inside YouTube, Netflix and Facebook, because they come from the same place as the videos.
- Ads on a phone that uses mobile data. With [Tailscale](guide:tailscale) you can use AdGuard Home on the road too.
# When you need help
## If something goes wrong
- **No internet on any device.** Is this computer on, and does AdGuard Home run? To get going at once, set the DNS in your router back to automatic.
- **One device still shows ads.** It asks somebody else. On Android, switch off **Private DNS**. On an iPhone, switch off **iCloud Private Relay**. In the browser, switch off **secure DNS**.
- **Only one client is in the list, your router.** The router asks for everybody. Blocking works, but rules for single devices do not. Set the DNS in the DHCP part of the router instead.
- **Ads come back now and then.** Your router may hand out a second DNS server. Leave that field empty, or type the address of this computer there too.
## A website or app stopped working
1. Open **Query Log** and use the app or website that does not work.
2. Look for a red line at that moment and open it.
3. Press **Unblock**. The website is allowed from now on, on every device.
In a hurry? Press **Pause blocking** in its widget on the [Status page](page:). It switches on again by itself.
- **The installation says that port 53 is taken.** Devices ask for addresses there, and only one program can use it. OneClickarr works around the usual one. If it still says so, look for Pi-hole or dnsmasq on this computer and switch it off first.
