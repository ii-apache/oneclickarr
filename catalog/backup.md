# Start here
A backup is a second copy of your things in another place. When a disk breaks, a file is deleted by mistake or the whole computer is gone, you get everything back from it.
## Which place to pick

- **A USB disk** is the cheapest. Plug it in, and you are done. Leave it plugged in, or plug it in once a week: a copy that is due is made as soon as the disk is there.
- **A NAS** is handy when you have one already. Don't pick the one your movies are on as your only place.
- **An online provider** also helps after a fire or a burglary. You pay by how much you store, so save your photos and files there and leave out the movies.

The best is two places: one at home and one online. Press **Add another place** for the second one.
## Set it up

1. Open [Backups](#/backups) and press **Set up backups**.
2. Pick the place.
3. Save the **recovery key** it shows. Put it in your password manager, on your phone or on paper. Your copies are locked with it, and nobody can open them without it.
4. Pick what should be saved, and press **Make the first copy now**.

The first copy can take hours when there is a lot. You can go on using everything meanwhile. After that only what changed is copied, which takes a minute or two.
## What happens every night

At 4 in the morning OneClickarr copies what changed. For the last part your apps are off for a moment, usually well under a minute, so the copy of their databases is exact. When someone is watching something, it waits. AdGuard, the VPN and the way in from outside stay on.

It keeps the copies of the last 7 days, 4 weeks and 6 months, and checks once a week that they are in good order. If a backup fails three times, you get a message on your phone through ntfy and by e-mail, when you have set those up.
## Which files are worth it?
- **Always:** the settings of your apps. They are small, and they save you days of work.
- **Always:** photos, and files you made yourself. Nobody can give you those again.
- **Usually not:** movies and shows. They are large, and you can get them again.
# More about it
## You make backups already

Do restic, Borg, Duplicati, Kopia or a job of your own run on this computer? OneClickarr finds the common ones and shows how old the newest copy is, and it tells you when one is late. It never starts, changes or deletes any of them. If you pick a folder that one of them uses, OneClickarr makes a folder of its own in there. See [What you already have](#/guides/already).
## Backblaze B2, step by step

1. Make an account at [Backblaze](https://www.backblaze.com/cloud-storage). The first 10 GB are free.
2. In the menu on the left, under B2 Cloud Storage, press **Application Keys**.
3. Press **Add a New Application Key**, type a name such as oneclickarr, and press **Create New Key**. Leave the other fields as they are.
4. Copy the **keyID** and the **applicationKey** into OneClickarr. The second one is shown only once.

OneClickarr makes the bucket, the folder your copies go in, by itself.
## Get something back

1. Open [Backups](#/backups) and press **Get something back**.
2. Pick a day.
3. Pick an app, or open a folder and tick the files you want.

An app goes back to the way it was that day. Files go in a folder called Restored in your main folder, so nothing is replaced.
## Everything on a new computer

1. Install OneClickarr on the new computer and open it.
2. On the first page, press **I have a backup**.
3. Pick the place, and type your recovery key.

Your apps come back with their settings, accounts and passwords, and so do the photos and files that were saved. The backups go on in the same place.
## Try it before you need it
Once in a while, press **Get something back**, pick a small file, and open it. Then you know how it works, and that it works.
# When you need help
## If something goes wrong

- **The desktop has the disk open.** Linux Mint and Ubuntu open a USB disk by themselves. Unmount it there without unplugging it, and try again.
- **There is no room left.** Save less, or connect a larger place. The oldest copies go away by themselves.
- **The key is gone.** While OneClickarr still runs, press **Recovery key** on the Backups page. If the computer is gone too, there is no way to open the copies.
## More about Backblaze
- [How to make and change the keys](https://www.backblaze.com/docs/cloud-storage-create-and-manage-app-keys)
