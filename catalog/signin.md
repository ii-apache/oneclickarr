# Start here
There are two logins, and you chose both in the first setup.
- **The password of OneClickarr** opens this page. You need it again for steps that can't be taken back, such as deleting an app or wiping a disk.
- **The login for your apps** is a name and a password. Every app you install gets it, so there is one to remember and no standard password is left.
## Open an app
Press **Open**. For most apps you are signed in at once, because OneClickarr knows your login. You can switch that off under [Settings, Logins](#/settings/logins).
Some apps keep the sign-in inside their own page, such as Kavita, Navidrome and Uptime Kuma. For these it works when you open them by their [easy address](#/guides/names). By their number, you type your name and password once.
## One login for everything
With [Authelia](guide:authelia), every app gets a button for one shared login. You sign in once, and the next app opens without asking. Your family can use it too, each with their own name.
You don't need it. It is good to have when several people use your server on several devices.
1. Open [Settings, Logins](#/settings/logins/single) and switch it on. OneClickarr installs Authelia and connects your apps.
2. Do **Set up a device** once on every phone and computer, so that the browser trusts your server.
Your own login keeps working in every app, also when Authelia is off.
# More about it
## Who can open OneClickarr?
Only you, and the people you made an [admin](#/guides/people/admins). Family members have their apps and the [page for the family](#/guides/family). They can't get in here, not even by its address.
## Change a password
- **Your login for the apps:** [Settings, Logins](#/settings/logins). It is changed in every app at the same time.
- **The login of somebody else:** [Accounts](#/people), at their name.
- **The password of OneClickarr:** [Settings, Logins](#/settings/logins) as well.
Change it here, and not in an app. If you did it there, OneClickarr can't look inside that app any more. It tells you, and asks for the new password.
# When you need help
## You forgot the password of OneClickarr
You need to get to the server itself. Open a terminal there and type:
`sudo rm /opt/oneclickarr/page/account.json && sudo docker restart oneclickarr`
Then open the page. It asks for the setup code, which is in the file `.env` in the folder you installed from (`/opt/oneclickarr/program` when you used the one line), and for a new password. Your apps are not touched. On a NAS, delete the file `page/account.json` in the folder of OneClickarr, and restart the container **oneclickarr**.
## You forgot the login for your apps
[Settings, Logins](#/settings/logins) shows your name there, and lets you choose a new password. The old one is not needed.
## An app does not take your login
1. Press **Fix it** at that app. It finds out whether the login is wrong and sets it right where the app allows that.
2. Wait five minutes if you tried many times. Some apps close the door for a while.
3. Look in the guide of the app under **Sign in**. A few apps want the e-mail address instead of the name.
