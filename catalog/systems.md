# Start here
## Which computers work?
Any computer from the last ten years, and most NAS. What you install is the same everywhere. How you install it differs.
- **Linux** (Ubuntu, Linux Mint, Debian, Fedora, Arch, openSUSE and what is made from them): the most complete one, and the best choice for a computer that stays on all day.
- **Raspberry Pi 4 or 5** with a 64-bit system: the same as Linux. Take a USB disk or SSD for the apps, because a memory card wears out.
- **A NAS** (UGREEN, Synology, QNAP, Unraid, TrueNAS): you paste a few lines into its Docker app.
- **Windows** 10 (2004 or newer) and 11: you double-click one file.
- **A Mac** with macOS 13 or newer: you paste one line.
All the ways start on [the front page of OneClickarr](https://github.com/ii-apache/oneclickarr#install).
The page [What works here](page:check) tries everything on your own computer, so you never have to guess.
## Linux and the Raspberry Pi
Open a terminal and paste this line:
`curl -fsSL https://raw.githubusercontent.com/ii-apache/oneclickarr/main/get.sh | sudo bash`
With ` -s -- --check` at the end it only looks whether OneClickarr fits, and changes nothing.
Docker, the program that runs the apps, is added when it is missing. A Docker you have already is used and left as it is.
## A NAS
1. Install Docker from the app center of your NAS. It can be called Docker, Container Manager or Container Station.
2. Make a project there with the name **oneclickarr-setup**, and paste the text from [this file](https://github.com/ii-apache/oneclickarr/blob/main/nas/docker-compose.yml).
3. Start it, and look at the log of **oneclickarr-setup**. It says the address of the page and your setup code.
That container stops when its work is done. The other two stay.
**For your media**, make a shared folder on the page of the NAS first and pick it in the first setup. Then you see your movies in the file app of the NAS too.
**What OneClickarr leaves to your NAS:** its disks and RAID, its own updates, and shutting down.
**TrueNAS:** make a dataset first, and write its path in the line FOLDER, such as `/mnt/tank/oneclickarr`.
**Synology:** its Docker is an older one, so OneClickarr can't connect folders of another NAS there. Everything else works.
## Windows
1. Download **OneClickarr.cmd** from [the front page](https://github.com/ii-apache/oneclickarr#install), and double-click it. If Windows says that it protected your PC, press **More info**, then **Run anyway**.
2. Windows asks for your permission. If Linux for Windows is missing, it is added now. Your computer may have to restart once, and then goes on by itself.
3. The page opens by itself.
OneClickarr gets a small Linux of its own, next to what you have. Your files and other programs stay as they are.
**Good to know**
- It runs while you are signed in, and starts when you sign in. Set Windows so that it doesn't go to sleep.
- Your drives show up with their letters. Storage Spaces and mirrored drives of Windows are simply a drive with a letter, and OneClickarr tells you when one of their disks fails.
- When a drive is unplugged, the apps that need it wait, and go on when it is back.
- **AdGuard Home can't block ads for your other devices** from here, because Windows doesn't pass on their questions. For that, use a computer with Linux, a Raspberry Pi or a Mac.
- Other devices can open the page when Windows knows your network as a private one: Settings, Network and internet.
**To take it away:** Settings, Apps, OneClickarr, Uninstall. Your files on the drives stay.
## A Mac
1. Open **Terminal**: press Command and the space bar, and type its name.
2. Paste the line for the Mac from [the front page](https://github.com/ii-apache/oneclickarr#install) and press Enter.
3. The page opens by itself.
OneClickarr gets a small Linux of its own, made with the free program Lima. It never asks for your password.
**Good to know**
- It runs while you are signed in. The Mac stays awake for it while it is plugged in.
- Your media go into the folder **OneClickarr** in your home, or on any drive you connect.
- A RAID made with Disk Utility or SoftRAID is simply a drive. When a disk of a Disk Utility RAID fails, you are told.
- If the Mac asks whether **limactl** may use a drive or take connections, choose Allow.
**To take it away**, open the Terminal and type `bash ~/.oneclickarr/OneClickarr.command --remove`
## Moving to another computer
You can start on an old laptop and move later. Make a [backup](#/guides/backup), install OneClickarr on the new computer, and choose **I have a backup** in the first setup. It also works between different systems.
# What was tried
Nobody can try every computer. The list in the README says honestly which systems were tried from start to end, and which not yet. When something doesn't fit on yours, the first look says so and changes nothing.
