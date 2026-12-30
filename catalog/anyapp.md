# Start here
The App store has the apps most people want. There are thousands more, and OneClickarr can install almost every one that runs in Docker.
## Add an app
1. Open [Add any app](page:store/add) in the App store.
2. Paste **one** of these: its Docker name, its page on GitHub or Docker Hub, the setup text from its website, or an app file from a friend.
3. OneClickarr reads what the app needs and shows it. Choose which folder it may use, if it needs one.
4. Press **Install**.
It then works like the others. It has a page of its own, with updates, backups and **Fix it**.
## Is it safe?
**Only add apps from people you trust.** OneClickarr shows what an app may reach before anything is installed. If that is more than usual, for example all of Docker, it says so and asks you first. It can't look inside the app.
Good signs are many users, a new version within the last months, and a website that explains it.
## Show a number on the Status page
Many apps can tell a number, such as how many recipes or tasks there are.
1. Open the app here, and press **Pick a number**.
2. OneClickarr asks the app and lists what it found. Choose the ones you like.
3. Give each a name, such as "Recipes".
Some apps want a key first. Their website says where it is, mostly under **API**.
# More about it
## Give it to a friend
On the page of the app, press **App file**. The text you get holds everything a friend with OneClickarr needs to install the same app. Passwords, addresses and folders of yours are not in it.
## Containers you made yourself
You don't have to add those. OneClickarr finds what already runs on this computer and shows it with the others. It never changes one by itself. See [What you already have](#/guides/already).
# When you need help
## If something goes wrong
- **It can't be read.** Look on the website of the app for a gray box that begins with `services:` or `docker run`, and paste that whole box.
- **It needs a database.** Take the setup text with `services:`. It has both, and OneClickarr installs them together.
- **It starts and stops again.** Open its **Log**. Mostly a setting is missing, and the last lines name it. Add it under **More settings**.
- **It does not run on this kind of processor.** Some apps are only made for PCs, and not for a Raspberry Pi. OneClickarr says so before it downloads anything.
