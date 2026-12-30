# Start here
## What it does
Nginx Proxy Manager gives your apps real names with a lock, such as `https://movies.example.com`. The lock means that nobody on the way can read along.
## Do you need it?
You need it for the [easy addresses](#/guides/names) and for [Vaultwarden](guide:vaultwarden), so it comes along with those by itself. OneClickarr does all the work in it, and you never have to open it. Look inside if you want to see and change the names yourself, or if you own a web address.
## No domain needed
OneClickarr sets everything up by itself:
1. Install it, and [AdGuard Home](guide:adguard) if you don't have it yet.
2. Switch on **Easy addresses** under [Settings, Network](#/settings/network). A minute later every app opens as `https://jellyfin.home` and so on.
3. Press **Set up a device** there once for each phone and computer, so they don't warn about the certificate your server made.

You find the names in Nginx Proxy Manager under **Hosts**, and the certificate **Made by this server** under **Certificates**. OneClickarr makes a new one by itself long before it ends.
## You own a domain
Then no device needs any preparation, and names look like `https://movies.example.com`.
1. At the company where you bought the name, add an entry of the kind **A** with the name `*` and the home address of this computer.
2. Make an **API token** there that may change the DNS of your domain.
3. [Open Nginx Proxy Manager](app:/) and sign in. This app uses an e-mail address as the name, which is shown on [its page](page:app/proxy) here.
4. Click **Certificates**, then **Add Certificate**, and pick **Let's Encrypt via DNS**.
5. Type `*.example.com` with your own domain, pick your company, put the token in the text field and press **Save**. It takes a minute or two.
A minute after that, OneClickarr gives every app a name under your domain, such as `https://jellyfin.example.com`. New apps get one too. You find them all under [Settings, Network](#/settings/network/locks), and the **Open** buttons use them.

Names need ports 80 and 443 of this computer. If another program has them, Nginx Proxy Manager starts without them, Vaultwarden still gets its lock, and the names have to wait. As soon as the ports are free, it takes them by itself.
## What OneClickarr does here
- It makes an entry for each app under **Hosts**, **Proxy Hosts**, with your certificate. You see them there and can change what you like.
- It leads the [easy addresses](#/guides/names), such as `jellyfin.home`, to your apps, if you use them.
- It gives [Vaultwarden](guide:vaultwarden) its lock. That one is not in the list of hosts, but in the file `custom/http.conf` of its settings. Your own lines in that file stay.
- It tells [AdGuard Home](guide:adguard) the names, if you have it, so they are found in your home at once.
- It never touches an entry that you made yourself.

You don't want this? Switch off **Names with a lock** in the same place, and its entries go away again.
## Please do not
Do not open ports 80 and 443 in your router. Everyone on the internet could then knock on your apps. If you need to do it anyway, install [CrowdSec](guide:crowdsec) first, which locks attackers out.
# Do more with it
## Give something else a name
For a program that OneClickarr did not install:
1. Click **Hosts**, then **Proxy Hosts**, then **Add Proxy Host**.
2. **Domain Names:** `printer.example.com`, with your own domain.
3. **Forward Hostname** and **Forward Port:** where it is now, for example `192.168.1.20` and `80`.
4. Switch on **Websockets Support**.
5. Under **SSL**, pick your certificate and switch on **Force SSL**. Press **Save**.
## What happens when somebody opens a name
1. The phone asks where `movies.example.com` is, and gets the address of this computer.
2. Nginx Proxy Manager takes the call on port 443 and shows the certificate, which is the lock.
3. It looks up the name in its list and passes everything on to the app.
So there are three places to look when something is wrong: the name, the certificate and the entry in the list.
## The certificate renews by itself
The widget on your [Status page](page:) shows how many days are left. It is good for a few months, and Nginx Proxy Manager gets a new one before that. The token at your company has to stay valid. If you delete it, renewing stops.
# When you need help
## If something goes wrong
- **"Internal Error" when you make the certificate.** The token is wrong or may not change the DNS. Make a new one. If it fails again, type 120 in **Propagation Seconds**.
- **The name is not found.** Some routers refuse names that lead into your own home. Look for "DNS rebind protection" in the router and allow your domain. With [AdGuard Home](guide:adguard) from the App store this does not happen, because OneClickarr tells it the names.
- **"502 Bad Gateway".** The app is off, or the name or port in the entry is wrong. Compare it with the line **Address for your other apps**.
- **The app opens, but parts of it do not work.** Switch on **Websockets Support** in the entry.
- **The page "Congratulations!" shows up.** The name reached this computer, but there is no entry for it. Check how it is written.
