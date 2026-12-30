# Start here
With easy addresses you open your apps as **jellyfin.home** instead of a number with a port. It is a comfort, not a must: the old addresses go on working.
## You have names already

Do you use Nginx Proxy Manager, Traefik or Caddy with names of your own? Then this part is done. [Settings, Network](#/settings/network) shows your names, your DNS and your certificate, and the Open buttons use them. Nothing below is needed. [How that works](#/guides/already/your-own-names)
## What you need

- [AdGuard Home](guide:adguard). It tells your devices where the names are. If you do not have it yet, a small window with its settings opens when you switch the names on, and OneClickarr installs it for you.
- Your router has to use this server for DNS. The guide of AdGuard Home shows how.
- This computer should keep the same address. Most routers call that a **fixed address**, a **static lease** or a **reservation**.
- Ports 80 and 443 of this computer have to be free, or belong to the [Nginx Proxy Manager](guide:proxy) from the App store. If another web server uses it, OneClickarr says so and leaves that one alone.
## Switch it on

Open [Settings, Network](#/settings/network) and switch on **Easy addresses**. A minute later the page lists all names. New apps get one by themselves.
## OneClickarr has a name too

It opens as **oneclickarr.home**. Its number, such as `http://192.168.1.5:8484`, goes on working next to it, and nothing can take that one away. It does not need AdGuard Home or Nginx Proxy Manager, so you can never be locked out:

- Settings, Network shows the number. Save it as a bookmark.
- OneClickarr tries its own name again and again. When it stops working, a notice on the Status page says so and shows the number.
- If the page is open and the name stops, a button leads you to the number.
- If you switch the easy addresses off while you use one, the page moves to the number by itself. You sign in once more there, because a browser keeps sign-ins for each address apart.
- At the server itself, `http://localhost:8484` always works.
# More about it
## Who does the work

Two apps from the App store share the work. [AdGuard Home](guide:adguard) tells your devices where a name is, and [Nginx Proxy Manager](guide:proxy) leads it to the right app. When you switch the easy addresses on, OneClickarr installs the ones you don't have yet and sets them up. In Nginx Proxy Manager you find the names under **Hosts**. OneClickarr only touches the ones it made.
## Names with a lock

Every easy address also opens with a lock, such as `https://jellyfin.home`. This server makes the certificates for that by itself, so you don't have to buy a domain. Each phone and computer gets to know your server once: press **Set up a device** under [Settings, Network](#/settings/network/seal).

From then on, the icons and buttons in OneClickarr open your apps with https on that device. OneClickarr tries it first. A device that does not know your server yet opens them without, so you never land on a warning. You can switch this off with **Open apps with https**.

- **Your apps** accept these certificates by themselves, also when they talk to each other.
- **TVs** mostly can't learn a new certificate. Use the address without the lock there, such as `http://jellyfin.home`. It goes on working.
- **Is it safe?** The certificate only counts for addresses in a home, never for a website. The key stays on your server.

If you own a web address already, [Nginx Proxy Manager](guide:proxy) can give every app a name such as `https://jellyfin.example.com`. No device needs any preparation then.
## You have names already

Does Nginx Proxy Manager, Caddy or Traefik already give your apps names? Then OneClickarr uses them for its **Open** buttons and changes nothing. See [What you already have](#/guides/already).
## Away from home

With [Tailscale](guide:tailscale), the same names work on the road. Two steps on its website are needed, once. [Settings, Network](#/settings/network) shows them under **Also away from home**, with the right values to copy, and puts a mark on each one that is done.

1. **Allow the address of this server.** On the [Machines page](https://login.tailscale.com/admin/machines), press the three dots next to this server and choose **Edit route settings**. Tick the one address that is listed there and save.
2. **Say who knows the names.** On the [DNS page](https://login.tailscale.com/admin/dns), press **Add nameserver**, then **Custom**. Fill in the address of this server, switch on **Restrict to domain**, fill in the ending, such as home, and save.

Only this one address goes through Tailscale. The rest of your home network stays out of it.

- **iPhone, Android, Windows and Mac** use the names right away.
- **Linux** computers need one command first: `sudo tailscale set --accept-routes`
- **Friends you only shared this server with** can't use the names. Tailscale gives them its own address of the server instead, and the message from [Accounts](#/people) has it.
# When you need help
## If something goes wrong

- **The browser searches for it.** Type a / behind it the first time, such as jellyfin.home/
- **It is not found.** Your device does not ask AdGuard Home yet. Switch its Wi-Fi off and on, and check that no "private DNS" or VPN is on.
- **An app says the address is not allowed.** Use its old address for that one.

- **It works at home, but not on the road.** Look at the two marks under **Also away from home**, and check that Tailscale is on.
- **It stopped after the router was changed.** This server may have a new address. Do the two steps for Tailscale again with the new one, and remove the old one there.

- **The browser warns about https.** This device does not know your server yet. Press **Set up a device** under [Settings, Network](#/settings/network/seal).
## More about AdGuard Home
- [How to change the DNS on each device](https://adguard-dns.io/kb/adguard-home/getting-started/)
