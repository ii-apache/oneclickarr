# Start here
Before a website opens, your device asks a server where to find it. That question is called **DNS**. With encrypted DNS, nobody on the way can read it.
## Why it matters

Normally this question travels like a postcard. Everybody who carries it can read it:

- **Your internet provider** sees every website your home looks up, on every phone, TV and computer. In many countries it may keep that list, and in some it may sell it.
- **Somebody on the way** can change the answer, and send you to a wrong page or an advertising page.
- **Networks that block websites** mostly do it here, by giving no answer.

Encrypted DNS puts the postcard into a sealed envelope. It goes to a company you chose, and only that company can open it.
## What it does not do

It is good to know the limits:

- **It is not a VPN.** Your internet provider still sees which servers you connect to, and often the name of the website too, at the moment you open it.
- **The one who answers sees the questions.** That is why you choose somebody who promises not to keep them.
- **It does not hide you** from the websites you visit.

For downloads, use a [VPN](guide:vpn) as well. The two work well together.
## Switch it on

1. Open [Settings, Network](#/settings/network/dns) and look for **Encrypted DNS**.
2. Pick who answers, or leave it at Quad9, and press **Set it up**.
3. If you don't have [AdGuard Home](guide:adguard) yet, a small window opens. OneClickarr installs it for you. It asks for all your devices, and blocks ads as well.

Did you choose servers in your own AdGuard Home before? Then there is no **Set it up**. The page shows whom it asks and whether that is encrypted, and changes nothing. If it is not encrypted, a button replaces the servers after it asked you. Lines for single names, such as those of your home, stay.

OneClickarr tries it before it keeps it. When it does not work in your network, everything goes back to how it was, and you read why.
## Tell your router

This is the one step OneClickarr can't do for you. Your router tells every device whom to ask, so it has to name this server.

1. Give this computer a fixed address in your router first. It is called a **fixed address**, a **static lease** or a **reservation**.
2. Open the page of your router. Its address is often printed on the bottom of the box.
3. Look for **DNS** in the settings for the home network or for **DHCP**. Type the address of this computer, without the number at the end.
4. If there is a field for a second DNS server, leave it empty, or type the same address again. With another one in it, some questions go past.
5. Switch the Wi-Fi of your phone off and on, and open a few websites.

A minute later, Settings says how many devices use it.
# More about it
## Who should answer?

- **Quad9** is a non-profit from Switzerland. It does not keep who asked, and gives no answer for websites that are known to be dangerous. A good choice for most homes.
- **Cloudflare** is a company from the US and very fast. It says that it deletes its records within 25 hours and never sells them.
- **AdGuard DNS** belongs to the makers of AdGuard Home. OneClickarr uses the one without blocking, because your own AdGuard Home does that already.
- **Another one** is for a provider where you have an account, such as NextDNS or ControlD. It shows you an address that starts with `https://` or `tls://`.

You can change it at any time. Your devices don't notice.
## This computer too

The switch **This computer too** lets the server and all its apps ask AdGuard Home as well. It is there on Linux computers where the system allows it. On others, and on a NAS, the step with your router does the same.

When AdGuard Home is stopped, the computer asks your provider directly, so it does not lose the internet. As soon as AdGuard Home is back, OneClickarr sends the computer back to it.
## And Unbound?

[Unbound](guide:unbound) goes another way. It asks nobody in the middle, but walks through the address books of the internet itself. Nobody gets the whole list then, but these books can't be asked in an encrypted way, so your internet provider can read along.

- **Encrypted DNS** hides it from your internet provider. The one you chose sees it.
- **Unbound** hides it from companies that answer. Your internet provider can see it.

Only one of them can be on. If you have both, Unbound waits until you switch encrypted DNS off.
## On the road

Away from home your phone does not ask your server. With [Tailscale](guide:tailscale) it can: on its [DNS page](https://login.tailscale.com/admin/dns), add the address of this server as a nameserver.

Without Tailscale, most phones can do it themselves. On Android it is **Private DNS** in the network settings, for example with `dns.quad9.net`. Switch that off again at home, or your phone goes past AdGuard Home.
## Undo it

Switch **Encrypted DNS** off in [Settings, Network](#/settings/network/dns). AdGuard Home then asks the servers it used before, and this computer does too. Your router can stay as it is.
# When you need help
## If something goes wrong

- **The one you chose did not answer.** Some networks block encrypted DNS, such as those of schools, companies and hotels. Try another one from the list. OneClickarr tries two ways for each.
- **None of your devices uses it.** They still ask your router. Look at the steps under **Tell your router**, then switch the Wi-Fi of one phone off and on.
- **Only one device is counted.** Your router asks for everybody. It works, but AdGuard Home can't tell your devices apart. Set the DNS in the DHCP part of the router instead.
- **No internet on any device.** This computer has to be on. To get going at once, set the DNS in your router back to automatic.
- **Port 53 is taken.** Another program answers these questions already, such as Pi-hole or dnsmasq. Pi-hole needs an extra program for this. Switch it off if you want to use AdGuard Home.
- **Port 53 is taken on a NAS of UGREEN.** Its system has a small program for names, dnsmasq. Normally it only answers the NAS itself, and AdGuard Home fits next to it. Update OneClickarr when it is older than 0.9.19, because that one did not know this. Don't switch dnsmasq off: virtual machines and the remote access of UGREEN use it.
## Is it really encrypted?

- Settings shows a green mark. OneClickarr looks every few minutes whether all the servers in AdGuard Home are encrypted ones, and asks for a website to see that an answer comes.
- In AdGuard Home, open **Query Log** and press on a line. It shows which server answered.
- In AdGuard Home, open **Settings**, then **DNS**. The first box holds the server it asks. Its address starts with `https://` or `tls://`, and both are encrypted.
- Quad9 has a [test page](https://on.quad9.net) that tells you whether your browser uses it.
## AdGuard Home says it is off

AdGuard Home has a page called **Protocols** (in older versions **Encryption settings**) with a switch **Encrypted DNS**. It is off, and that is fine. It means something else:

- **From your home to the internet:** this is what OneClickarr encrypts. Your internet provider can't read it any more.
- **From your phone or TV to AdGuard Home:** this is what that switch is for. These questions only travel inside your own home, through your own Wi-Fi, which is encrypted already.

With that switch on, every single device would have to be set up by hand for it, and many TVs can't do it at all.
