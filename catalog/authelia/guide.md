# Start here
## What it does
You sign in once, and your apps know who you are. Authelia asks for your name and password, and the other apps ask Authelia.

It uses the same name and password as your apps already have, so there is nothing new to remember.
## Before you start
Do this once on each phone and computer, so that the browser shows no warning:
1. Open [Settings, Network](#/settings/network/seal) and press **Set up a device**.
2. Follow the steps for your device. The page checks whether it worked.
## Sign in with it
1. Open one of your apps, for example with its **Open** button.
2. Click the button for the one login. In most apps it is called **Sign in with one login**.
3. Type your name and password. This is the last time on this device for a while.
4. Open the next app and click the same button. It opens without asking.
## Your own login still works
Every app keeps its own login next to the new button. If Authelia is ever off or broken, you sign in the way you did before. Nobody is locked out.
## Your family
Everyone in [Accounts](#/people) can use it, with their own name and password. It opens only the apps you gave them. Apps that show your server's insides, such as Portainer, stay for you alone.
# Do more with it
## Which apps have the button
[Its page](page:app/authelia) lists every app that is connected. New apps from the App store are connected by themselves.

Some apps can't ask Authelia, for example Sonarr and qBittorrent. For those, the **Open** button in OneClickarr signs you in. You can switch that off under [Settings, Logins](#/settings/logins/single).

Three apps have a small detail of their own:
- **Kavita** needs its [easy address](#/settings/network/names) with https, and asks you to press **Accept** the first time.
- **Vaultwarden** asks for your master password after the one login. That password unlocks your vault, and nobody else can know it.
- **RomM, Portainer and Tdarr** always open at the number of your server, such as `192.168.1.10:8086`, because they only accept one address.
## Phones and TVs
The apps of Audiobookshelf and Immich have the button too. Apps on a TV, and most other phone apps, ask for the name and password as before.
## Away from home
The button leads to the address of your server at home. Away from home, sign in to the app with its own name and password.
## Switch it off again
Open [Settings, Logins](#/settings/logins/single) and switch it off. OneClickarr takes the button out of every app first.
# When you need help
## If something goes wrong
- **The browser warns about the address.** This device does not know your server yet. Do the steps under "Before you start".
- **It says the password is wrong.** After six wrong tries you have to wait five minutes. This keeps strangers from guessing.
- **"Account not found" after signing in.** That app does not have an account for this person. Add it under [Accounts](#/people).
- **The button is missing in an app.** Open [the page of Authelia](page:app/authelia) and press **Connect again**.
- **You came back to the sign-in page of the app.** Open the app with its **Open** button in OneClickarr, not with an old bookmark.
