## What it does
Your address book, the same on every phone and computer.
## Install
1. Press **Add** at the top of this page. It is ready after a few seconds.
2. [Open Nextcloud](app:/apps/contacts) and click the people at the top.
## Bring your contacts along
1. Export them from Google or iCloud as a **vCard** file, which ends in .vcf.
2. In Contacts, click **Contacts settings** at the bottom left, then **Import contacts**, and pick the file.
## On your phone
- **iPhone and iPad:** open **Settings**, then **Apps**, **Contacts**, **Contacts Accounts**, **Add Account**, **Other**. Choose the CardDAV account, and fill in the address of Nextcloud, your username and your app password.
- **Android:** install the app **DAVx5** and the Nextcloud app. In the Nextcloud app, open **Settings** and press **Sync calendar & contacts**.
## Groups
Open a contact and type a group, for example "Family". You can then write to all of them at once in Mail, or share a file with less typing.
## Good to know
Phones often insist on a secure address that starts with https. [Tailscale](guide:tailscale) or [Nginx Proxy Manager](guide:proxy) can give you one.
## If something goes wrong
- **The phone does not connect.** Use an app password. In Nextcloud, click your picture, then **Personal settings**, then **Security**.
- **People are there twice.** That happens when the phone also keeps them in Google or iCloud. Keep them in one place only.
