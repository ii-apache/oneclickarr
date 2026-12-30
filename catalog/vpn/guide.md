# Start here
## What it does
Gluetun sends your downloads through a VPN, so others see the address of the VPN and not yours. If the VPN stops, the downloads stop too, so your address never slips out.
## Get the file from your VPN
Any VPN that offers **WireGuard** works. Not sure which one? Look at the [Compare page](page:choose/vpn). Then make the file on their website, on this computer:
- **Proton VPN:** sign in at account.protonvpn.com, open **Downloads**, then **WireGuard configuration**. Type a name, pick a server, press **Create**, then **Download**.
- **Mullvad:** sign in at mullvad.net, open **WireGuard configuration**, press **Generate key**, pick a server and download the file.
- **AirVPN:** open the **Client Area**, then **Config Generator**. Pick **WireGuard** and a server, then press **Generate**.
- **IVPN:** open your account, then **WireGuard**, then the configuration generator.
- **Surfshark:** open **VPN**, then **Manual setup**, then **Desktop or mobile**, then **WireGuard**. Pick **I don't have a key pair**, type a name, press **Generate a new key pair**, then **Choose a location** and download the file.
- **NordVPN:** open **NordVPN** in your account, then **Advanced Settings**, then **Set up manually**. Pick a server, then **WireGuard**, and download the file.
The free plan of Proton VPN works too, but its free servers do not allow torrents. Use it with SABnzbd only.

The file ends in `.conf`. Treat it like a password.
## Put it in
1. Press **Choose file** on this page, pick the file and press **Install**. If the VPN is installed already, do it under [Settings](page:app/vpn/settings).
2. After a minute this page shows the address others see. It should be another one than your own, which you find at [ipleak.net](https://ipleak.net).
qBittorrent and SABnzbd now go through the VPN. Everything else on this computer stays as it was.
## What it does, and what it does not do
- **It hides your address** from others who share the same torrent, and it hides from your internet provider what you download.
- **It does not make you invisible.** The VPN company could see it, so pick one that keeps no records.
- **It does not protect against viruses.** Only take files from places you trust.
## You have a Gluetun already
Did you set up Gluetun yourself before OneClickarr? Then you don't need this one. Switch on [Use your own Gluetun](#/settings/already/own_vpn), and the download apps go through it. OneClickarr changes nothing in it.
# Do more with it
## Check it yourself
1. Open [ipleak.net](https://ipleak.net) and press the button for the torrent test. It gives you a magnet link.
2. Add it in qBittorrent.
3. The page shows the address that others see. It has to be the one of the VPN, not yours.
## Get more speed
- Choose a server in your own country or next to it.
- Try two or three servers. They differ a lot.
- A VPN that allows **port forwarding** can help torrents with few seeds. It is not needed to start.
## Change the country later
1. Make a second file at your VPN, for another country or city.
2. In the widget of Gluetun on your [Status page](page:), press **Add another server** and pick the file.
3. From now on, **Use this one** changes between them. Your download apps wait for a moment and go on.

The widget also shows the address and the country that others see.
## If the VPN drops
Your download apps lose the internet until it is back, so your own address never shows. Gluetun can only be removed after your download apps, so they never lose their protection by accident. When it stays away, press **Add another server** in its widget and pick a fresh file: your downloads change to it by themselves.

To let one app go without the VPN, open its page, then **Settings**, and switch the VPN off there.
# When you need help
## If something goes wrong
- **It connects and drops all the time.** Take another server first. Then look at [the log](page:app/vpn/log). "Healthcheck" lines mean that the connection is not steady.
- **The download apps do not open.** They wait for the VPN. As soon as it is back, they are too.
- **The file worked yesterday.** Many VPNs allow only a number of devices or keys. If you made a new key for your phone, the old one may have been removed.
## It does not connect
- Make a new file for another server. Single servers are sometimes down.
- Check that your VPN account is still paid.
- Some files hold the words "your private key" instead of a real key. Then follow the steps on their website again and let it make a key for you.
