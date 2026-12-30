# Start here
A UPS is a battery between the wall and your server. When the power goes out, it takes over at once. A small one keeps a home server on for 10 to 30 minutes, which is plenty for shutting down the right way. Without one, a power cut can damage a disk or a database.
## Which one to buy

- Look for a **USB data port**, so the server can hear that the power is out. Most models of APC, CyberPower and Eaton have one.
- Add up what you plug in. A small server uses 20 to 80 watts, a NAS about the same. A UPS of 600 VA is enough for most homes.
- Plug in your **router** too. Then the message that the power is out still reaches you.
## Connect it

1. Plug the server into the UPS, into one of the outlets marked **battery**. Some outlets only protect against surges.
2. Connect the data port of the UPS to a USB port of the server, with the cable that came with it.
3. Open [Settings](#/settings/power), go to **Power cuts** and press **Connect a UPS**.
4. Press your UPS in the list.

The Status page shows the battery now, how long it would last, and how much you use.
## When it shuts down

It shuts down when the battery is at 30%, or when it lasts only 5 more minutes, whichever comes first. You can change both in Settings. If the power comes back before that, nothing happens.

You get a message when the power goes out, when it is back and when the server shuts down, if [ntfy](#/app/ntfy) or outgoing e-mail is set up.
## Try it

Pull the plug of the UPS out of the wall for half a minute, not the one of the server. The Status page says that the power is out. Put it back in, and it says that the power is on.
# More about it
## This computer watches a UPS already

If NUT or apcupsd is set up here, OneClickarr finds it and shows it on the Status page. You type nothing, and shutting down stays the job of the program you have. See [What you already have](#/guides/already).
## The UPS is connected to a NAS

Only one computer can hold the USB cable, but it can tell the others.

- **Synology:** Control Panel, Hardware & Power, tab UPS. Tick **Enable UPS support** and **Enable network UPS server**. Press **Permitted devices** and add the address of this server.
- **QNAP:** Control Panel, External Device, tab UPS. Tick **Enable network UPS master** and add the address of this server.

Then press **It is connected to my NAS** in OneClickarr, and type the address of the NAS.
## Switch on again by itself

When the power is back, the server has to start again. That is a setting of the computer itself: press Del or F2 right after switching it on, and look for **Restore on AC Power Loss** or **After Power Failure**. Set it to **Power On**. Your apps start with it.

If the power comes back while the server is off but the UPS is not empty yet, the computer does not notice. Then press its power button.
# When you need help
## If something goes wrong

- **It is not found:** use the cable that came with it, and another USB port. The flat cable of older APC models looks like a network cable, but it is not one.
- **It does not answer:** unplug the USB cable for ten seconds and plug it in again.
- **Another program has it:** two programs on one cable cut each other off, so OneClickarr leaves it to the one that was there first and says which one it is. With NUT, let it answer other programs on this computer (`LISTEN 127.0.0.1 3493` in its `upsd.conf`), and OneClickarr listens along. With PowerPanel or another one, close it first if you want OneClickarr to watch the UPS.
## More about UPS models
- [The list of all models that work](https://networkupstools.org/stable-hcl.html). OneClickarr uses the same program, called NUT.
