# Start here
## What it does
Nextcloud keeps your files the same on all your devices, like Google Drive or Dropbox, but on your own computer. It can also hold your calendar and contacts.
## First look
1. [Open Nextcloud](app:/) and sign in with your app login.
2. Drag a file onto the page to upload it.

The [Files page](page:files) of OneClickarr shows the same files. What you add or change there appears in Nextcloud by itself.
## On your computer and phone
1. Install the app **Nextcloud** from [nextcloud.com/install](https://nextcloud.com/install/), or from the app store of your phone.
2. Type the address you see when Nextcloud is open in your browser, and sign in.
3. Choose which folders to keep the same everywhere.
## Give your family their own account
The easiest way is the [Accounts page](#/people). It makes the login here and in your other apps at once.
## Share a file
Click the share button next to it. Type the name of another user, or make a link. The link only works for people who can reach your server.
# Do more with it
## Let it send e-mail
Fill in **Outgoing e-mail** in the [settings](page:settings) of OneClickarr once. People can then reset a password and hear about shared files.
## Calendar, contacts, notes and more
Press Add on the [plugins page](page:app/nextcloud/plugins).
## Something deleted or changed by mistake
- **Deleted:** click **Deleted files** at the bottom left, then restore the file.
- **Changed:** click the three dots on the file, then **Details**, then **Versions**. Pick the day and restore it.
Both stay for about 30 days, or shorter when room gets tight.
## Share the safe way
When you make a link, open its settings. You can set a password and an **expiration date**, and choose whether people may change something. For collecting files from others, make a link that only allows uploading.
## Photos from your phone
In the phone app, open **Settings**, then **Auto upload**, and pick the camera folder. Every new photo goes to Nextcloud. If you mostly care about photos, [Immich](guide:immich) shows them nicer.
## A folder on your computer without the program
Every computer can open Nextcloud as a drive. In **Files settings** at the bottom left you find the address for **WebDAV**.
# When you need help
## If something goes wrong
- **A large file does not upload.** Use the program for your computer instead of the browser. It goes on after a break.
- **Two versions of a file, one with "conflicted copy".** Two people changed it at the same time. Look at both, keep the right one, and delete the other.
- **Warnings in the administration settings.** Most are tips for servers that are open to the internet. At home you can leave them.
- **It is slow.** The first minutes after a start are always slower. If it stays slow, look at the memory on the [Status page](page:).
## "Access through untrusted domain"
Nextcloud only accepts the address you gave during the setup. Change **Address of this server** in the [settings](page:settings) of OneClickarr if it is another one now.
