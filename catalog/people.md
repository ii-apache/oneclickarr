# Start here
Everybody who uses your server should have their own login. Then each person has their own list of what they watched, their own place in a book and their own files, and nobody can change your server by accident. Keep your own login for yourself, because it can change everything.
## Add a person

1. Open [Accounts](#/people) and press **Add a person**.
2. Type their name. The username is filled in for you.
3. Keep the password that OneClickarr made, or type one with at least 10 characters.
4. Pick the apps they may use.
5. Do they live somewhere else? Then tick that too.
6. Press **Add**.

A moment later they have an account in each of those apps, with the same username and password.
## Give them their login

Press **Send login** next to their name. It shows a message with the addresses, the username and the password. Copy it and send it to them.

You can also give them a [page of their own](#/guides/family), with their apps and help for a phone or TV.

The addresses work on your home network. For people who live somewhere else, see the next chapter.
## Let them in from their own home

Press **At their home** next to their name. The window leads you through it. You need [Tailscale](guide:tailscale), and it installs that too if it is missing.

1. Open the [Machines page](https://login.tailscale.com/admin/machines) of Tailscale. Press the three dots next to this server, then **Share**.
2. Pick **Copy invite link**, press **Copy share link**, and paste it in the window.
3. Copy the message that appears and send it to them. It has every step for their side.

On their side it is: get the free app Tailscale, open the invitation, sign in, switch it on, and open their page. They do it once for each device.

- **What they can reach:** only this server, and nothing else of your home. Each app still asks for their login.
- **One invitation for everybody:** switch on **Reusable link** at Tailscale, and tick **Use it for everybody** in the window.
- **On a TV:** Apple TV and Google TV have the Tailscale app in their store. Roku, Samsung and LG TVs can't run it, so a small streaming box is the way there.
- **To lock somebody out:** remove them here, and also under **Share** on the Machines page.
# More about it
## People who had accounts already

When you bring in apps that ran before OneClickarr, the accounts in them show up here by themselves. Nothing about them changes. Apps never tell a password, so OneClickarr does not know theirs. To give such a person more apps, press **Change** and type a new password. It then counts in all their apps.

Accounts with the same name in several apps become one person. If you added somebody inside an app, press **Find accounts in my apps**.
## A new password

Press **Change** next to their name, press **Make one**, and save. It changes in all their apps at once. When somebody changes the password inside an app by themselves, it only changes in that app.
## Children

Under **May see**, pick an age. Jellyfin, Kavita and Komga then hide titles that are rated for older people. Jellyfin also hides movies and shows without any rating. The other apps have no such limit, so leave out the ones that are not for children.

Ratings come from the internet and are sometimes wrong. Sign in once as the child to see what is there.
## Admins

An admin helps you look after the server. Press **Make admin** next to their name, and type your OneClickarr password. They then open the same page as you, with their own name and password, and manage every app.

- **You stay the owner.** An admin can't remove you, see or change your login, or decide who is an admin.
- **The computer itself stays yours.** An admin can't choose folders of this computer, open this page to the internet, or add an app that could control the whole computer.
- **Inside the apps** an admin could still delete your account. OneClickarr looks every 15 minutes, puts your account and your rights back, and tells you. In an app where your account was deleted, your own lists start new, such as what you watched.
- **A changed password** may have been you, so OneClickarr asks first. Open the settings of the app and press **Give me my login back**.
- **Portainer** stays yours alone, and so do new apps that control the whole computer. With those, somebody could take over everything.
- **What an admin changed** has their name next to it under [History](#/history).

Press **Remove admin** to take it back. They are signed out at once and keep a normal account.

Family without **Admin** next to their name can't open OneClickarr at all.
## Apps you add later

With **Also apps I add later** on, a new app gets an account for this person by itself. To leave an app out, press **Change** and take its tick away. That closes the account they have there.
## The sign-in name in Komga and Immich

These two ask for an e-mail address instead of a username. If you did not type one, it is the username with @example.com behind it. The message from **Send login** has the right one in it.
## Books they ask for

In **Bindery**, family can look at the library and ask for books and audiobooks. You see each wish there and say yes or no. They can't delete anything.
## Apps where people make their own account

- **Plex** people make an account at plex.tv. Then share with them in Plex under Settings, Manage Library Access.
- **Vaultwarden** people make their account on its page, because nobody else may know their main password.
## Remove a person

Press **Remove**. Their login stops working everywhere. Their files in Nextcloud and their photos in Immich stay, in case you still need them. In the other apps the account is gone.
# When you need help
## If something goes wrong
- **Somebody can't sign in.** Capital letters count in passwords. Press **Send login** again and let them copy it.
- **They see fewer movies than you.** Look at **May see**. Movies without a rating are hidden for children.
- **An app is missing for them.** Press **Change** and tick it.
- **They live somewhere else and nothing opens.** The addresses only work in your home. Press **At their home** next to their name.
- **A yellow app name.** The reason is written below it. Press **Try again** when it is solved. An app that is stopped gets the account when you start it.
- **Seerr needs Jellyfin or Emby.** Seerr uses the people from there, so a person needs an account in one of them first. OneClickarr picks it for you.
