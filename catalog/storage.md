# Start here
OneClickarr can keep everything on this computer, on a second disk, on a RAID array or on a NAS. You can also mix them: movies on the NAS, everything else here.
## What is what

- **An extra disk** is a second drive in this computer, or a USB disk or USB box you leave plugged in.
- **A NAS** is a small box on your home network with disks inside. Synology, QNAP, TrueNAS and Unraid are well-known ones.
- **RAID** is several disks that work as one. When one disk fails, your files are still there. RAID is not a backup: a file you delete is gone on all disks.
## Where are my files?
The main folder you picked during the setup holds everything. You see it under [Files](#/files):
- **media** has a folder for movies, shows, music, books and more.
- **downloads** is where files arrive. Leave it alone, because the apps look after it.
- **photos** and **cloud** belong to Immich and Nextcloud.
A movie can be in downloads and in media at the same time without taking double the room. It is one file with two names, as long as both folders are on the same disk.

**To send somebody a file with a link**, use [Nextcloud](guide:nextcloud). Put the file in it and press the share button next to it. The file explorer here is only for you.
## Change where movies, shows or music are

1. Open [Files](#/files) and press the pencil next to **Movies**, or next to what you want to change.
2. Press **Change** next to the folder, and pick another one. OneClickarr asks whether your files should come along, and tells your apps.

With **Add a folder**, one more folder shows up in the same place. That only shows its files here. It moves nothing, and your apps keep the folders they have.
## Anime in a folder of its own
Anime shows get their own folder and their own tile in Files. When you add a show, OneClickarr puts it in the right one of the two. As soon as you have the first anime, Jellyfin, Emby and Plex get a library for it.
- Do you have a Sonarr from before with two folders, one of them called anime? Then OneClickarr shows under **Settings**, **Downloads and space** where each one is, and which shows are in the wrong folder. It changes nothing there until you switch on **Also sort in your own Sonarr**.
- Anime films stay with your movies. Do you want them apart? Pick another folder in Radarr when you add one.
## Folders your apps had before OneClickarr

If Sonarr, Radarr, Lidarr, Jellyfin or a download app ran on this computer already, OneClickarr reads which folders they use. What is in them shows up under Movies, TV shows, Music and so on by itself. A folder that does not belong there: press the pencil, then **Leave out**. Nothing is deleted by that.

While **Look only** is on, you can open and download these files, but not change them.
## Download to a fast drive first

Downloading and unpacking writes everything two or three times. An SSD does that quickly and without a sound. When it is done, Sonarr, Radarr or Lidarr puts the finished file on your NAS or your large disk and clears the SSD.

1. Open [Files](#/files) and press **Set it up** in **Download to a fast drive first**. You also find it in [Settings](#/settings/downloads/fast).
2. Pick the SSD and press **Use this drive**. Your download apps stop for a moment, and what they have now is taken along.

- **How much room does it need?** 100 GB is fine for most. A large film in 4K can need more than that while it is unpacked.
- **Torrents** stay where they are, unless you switch on **Torrents too**. A torrent stays on the SSD as long as you share it.
- **Do you have this already?** Then OneClickarr shows how it is, and leaves it alone. It also counts when only the unfinished downloads are on the SSD. When you install Sonarr or Radarr here, they get the same folder, so they can take over what your own SABnzbd finished.
- **To stop:** press **Switch off** there. Everything goes back to the main folder.
## Look at the whole computer

Under your media, [Files](#/files) has a part called **The whole computer**. It shows:

- **This computer's own drive**, with every folder on it.
- **Every other drive** that is connected, USB sticks as well.
- **Every network folder** this computer uses, such as one from a NAS.

There you can look around, open files, download them, and copy them to your media. Press the three dots next to a file, then **Copy to a folder**.

Nothing can be changed or deleted there, so you can't break anything by accident. Files with a lock belong to the system, and only the system may open them. Hidden files show up when you press **Show hidden files**.

Only you as the owner see this part. An admin can't open it. You can switch it off in [Settings](#/settings) under **The whole computer in Files**.

On Windows and on a Mac, this shows the small Linux that Docker runs in, not the drives of Windows or the Mac.
## Connect a NAS

1. On the NAS, make a shared folder, for example **media**. Its settings call this Shared Folder, Share or Dataset.
2. On the NAS, make a user for OneClickarr, and let it read and write in that folder. Use a password without a comma.
3. Here, open [Files](#/files) and press **Connect a NAS or a disk**. OneClickarr looks around on your network.
4. Press your NAS, type that user and password, and press the folder.
5. Pick what you want to keep on it. OneClickarr makes the folder, takes along what you have, and tells your apps.

You never have to change anything inside the apps. For them, the folder has the same name as before.
## Connect a USB disk or a USB box

A USB box holds several disks on one cable. Shops call it a **DAS**.

1. Plug it in, into a blue USB plug or USB-C. The older, black ones are ten times slower, and OneClickarr says so.
2. Open [Files](#/files) and press **Connect a NAS or a disk**. You see the box and every disk in it.
3. A disk with files on it: press it. It opens the way it is, and nothing on it changes.
4. An empty disk: press **Prepare the empty disk**. See the next part.

After that OneClickarr opens it by itself, also when the computer was restarted or the cable was out.
## Make a RAID, or wipe disks

Press **Wipe disks or make a RAID** in the same window.

1. Pick the disks. OneClickarr looks into each one and says what is on it: how much, and the names of the folders. It only reads.
2. Choose what they become.
3. Read the warning and type your OneClickarr password. **Everything on these disks is gone after that.** Copy what you need somewhere else first.
4. Wait a minute or two. The new place opens by itself under [Files](#/files), and OneClickarr asks what you want to keep on it.

What they can become:

- **Everything twice** (RAID 1). You get half of the room. One disk may break, and nothing is lost. The best choice for most homes, with two disks or more.
- **Safe, with more room** (RAID 5), from three disks on. Only the room of one disk is used for safety. One may break, and nothing is lost. Filling a new disk takes a day or more, and until then no other may break.
- **One big place.** All the room, and no safety. When one disk breaks, everything is lost. Only for what you can get again.
- **Each disk on its own.** When one breaks, only what was on it is lost.

RAID keeps you going when a disk breaks. It is not a backup: what you delete or a virus damages is gone on all disks. For your photos and documents, set up [backups](#/guides/backup) too.
## Your disks are safe

OneClickarr is careful with everything that is plugged in:

- A disk with something on it is never changed by itself. It can only be opened the way it is, or wiped by you.
- "Empty" means that OneClickarr looked at thousands of places on it and found nothing at all.
- It never wipes the disk of the system, a disk that something uses, one that your computer opens at every start, or one inside the computer with another system on it.
- If a disk changed after you looked at it, or if there is any doubt, nothing is wiped.
# More about it
## Taking it out

Press the three dots of the disk under [Files](#/files) and choose **Take out safely**. The apps that use it stop, everything is written to the disk, and its card says when you can unplug it. Plug it in again, and your apps go on.

If the cable comes out by accident, your apps stop within a few seconds and wait. They can't write into nothing. The file that was being written at that moment can be damaged, and the rest stays as it was.
## A disk of your RAID broke

The Status page and your phone tell you. Your files are still there.

1. Get a new disk. It has to be at least as big as the old one.
2. Look for the broken disk. Most boxes show it with a red light. Press **Take out safely** first if your box can't change disks while it runs.
3. Put the new one in. If the card of the drive says that it does not open, press its three dots and **Go on with one disk**.
4. Press the three dots and **Put a new disk in**. It has to be empty, and it asks for your password.

Everything is copied to it. That can take many hours, and your apps go on meanwhile.
## A RAID you have already

OneClickarr only opens it. It never repairs it, builds it again or changes it. It watches it, though, and tells you when a disk fails.

- **Boxes and cards with their own RAID** show it as one single disk. Connect that like any other disk. The box itself has to tell you when a disk in it breaks, often with a light or a program from its maker.
- **Made by Linux** (mdadm, LVM, btrfs, ZFS): it shows up by itself, or with a button **Open it**. If a program is missing, OneClickarr installs it for you.
- **mergerfs and Unraid**: they are open as a folder already. Press **Browse** and pick it, for example /mnt/user or /mnt/storage.
- **Made by the board of the computer** (Intel, AMD): it often opens the same way. If not, the window says so.
## A RAID from Windows or a Mac

A RAID can only be opened by the kind of system that made it:

- **OneClickarr on Windows** uses what Windows made: Storage Spaces, mirrored volumes and RAID from the board. For you it is a drive with a letter.
- **OneClickarr on a Mac** uses what the Mac made, with Disk Utility or SoftRAID.
- **On Linux**, a RAID from Windows or a Mac is recognized and left alone. You can keep it in the other computer, share its folder there, and connect that share here like a NAS.
## A USB box that is good for this

- It has a **power supply of its own**. Disks that take their power from the cable of the computer drop out sooner or later, above all on a Raspberry Pi.
- It is made to run all day, and its fan is not too loud for the room.
- "JBOD" or "single" in its settings shows every disk by itself. Then OneClickarr can make the RAID and tell you when one breaks. With the RAID of the box, only the box knows.
- Disks from a NAS series are made to run day and night.
## Which connection, SMB or NFS?

SMB works on every NAS, and OneClickarr uses it by itself. NFS is a little faster for many small files, but the NAS has to allow this computer by its address. If you don't know which one to take, take SMB.
# When you need help
## When the NAS is off

Your apps wait for it. An app that needs the NAS does not start without it, so it can't fill up this computer by mistake. As soon as the NAS answers, OneClickarr starts them again.
## If something goes wrong
- **A disk is not in the list.** Does it have power? Try another cable and another plug, wait ten seconds and press **Look again**.
- **It says "does not open".** Unplug the box, wait ten seconds, switch it on first and then plug it in. All disks that belong together have to be there.
- **It can't be wiped.** The list says why. Most often the computer still has it open: close its windows, or disconnect it under [Files](#/files) first.
- **Wiped by mistake?** Stop using the disk at once. A company for data rescue can sometimes bring parts back, as long as nothing new was written.
- **The NAS is not found.** Type its address by hand. You find it in the menu of your router or on the NAS itself.
- **"Permission denied".** The user on the NAS needs the right to read **and** write in that folder. Many NAS have this in two places, for the share and for the folder.
- **Movies stop to load.** Connect this computer and the NAS with cables, not Wi-Fi.
- **The disk is full.** [What takes up space](#/space) shows the largest titles and what nobody watches.
## More about your NAS
- [Synology: make a shared folder](https://kb.synology.com/en-us/DSM/help/DSM/AdminCenter/file_share_create?version=7)
- [TrueNAS: make an SMB share](https://www.truenas.com/docs/scale/shares/smb/addmanagesmbshares/)
