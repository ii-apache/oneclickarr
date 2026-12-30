# Start here
## What it does
Lamps, sockets, heating, door sensors and vacuum cleaners from many brands, in one app. And they can work together: when a film begins, the lights go down.
## First look
[Open Home Assistant](app:/) and sign in with your app login. Your account, your country and your clock are set already.
## Add your devices
1. Open **Settings**, then **Devices & services**.
2. Under **Discovered** you see what it found in your network. Press **Add** next to a device you know.
3. Not in the list? Press **Add integration** and type the brand, for example `Hue` or `Shelly`.

Lamps, sockets and open doors then also show up in the widget on your [Status page](page:), and you can switch them there.
## On your phone
Install the app **Home Assistant**. It finds your server when you are at home. Its address is on [its page](page:app/homeassistant). The app can also tell Home Assistant whether you are at home, if you allow it.
## Good to know
- Everything runs in your house and works without internet, unless a device itself needs the cloud of its maker.
- It runs outside of the walls the other apps have, because it has to search your network. Install it only on a computer in your home.
- It is part of the [backup](page:backups).
# Do more with it
## What OneClickarr connects
- [ntfy](page:app/ntfy): Home Assistant can send you messages. The action is called **Send a notification message**, and the target is **OneClickarr**.
- [Jellyfin](page:app/jellyfin): it knows whether something plays, on which device, and can pause it.
## Your first automation
Lights down when a film starts:
1. **Settings**, **Automations & scenes**, **Create automation**, **Create new automation**.
2. Under **When**, choose your player from Jellyfin and **starts playing**.
3. Under **Then do**, choose your lamp and **Turn off**, or a low brightness.
4. Press **Save**. Try it with a film.
## Zigbee and Z-Wave
Small sensors often speak Zigbee or Z-Wave. For those you need a USB stick on this computer. This version of Home Assistant can't see it by itself. The easy way is a small bridge with a network plug, which it finds like any other device.
# When you need help
## If something goes wrong
- **The page does not open from another device.** A firewall on this computer may block port 8123. On Ubuntu and Mint, this command opens it for your home: `sudo ufw allow 8123/tcp`. If you changed the port, use yours.
- **A device is not found.** It has to be in the same network. A guest Wi-Fi is a different one.
- **It does not start after you changed a file by hand.** Open [its log](page:app/homeassistant/log). The line with `Invalid config` names the place.
