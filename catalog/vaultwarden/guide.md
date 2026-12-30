# Start here
## What it does
Vaultwarden keeps your passwords in a safe on your own computer and fills them in for you. It works with the free apps of Bitwarden.
## Before you start
It holds all your passwords, so it only works over an address with a lock (https). [Nginx Proxy Manager](guide:proxy) gives it that lock, and is installed together with it. OneClickarr sets both up, and you don't need a domain.

Each phone and computer has to get to know your server once. Until then the browser shows a warning, and the Bitwarden app does not connect:
1. Open [Settings, Network](#/settings/network/seal) and press **Set up a device**.
2. Follow the steps for your device. It takes a minute, and the page checks whether it worked.
## Make your account
1. [Open Vaultwarden](page:app/vaultwarden) with its button. The address has to start with `https://`.
2. Click **Create account**. Choose a long master password that you use nowhere else, and write it on paper. Nobody can bring it back if you forget it.
3. When everyone in the family has an account, open the [Settings](page:app/vaultwarden/settings) here and switch **Allow new accounts** off.
## On your phone and in your browser
1. Install **Bitwarden** from the app store of your phone or the extension page of your browser.
2. On the sign-in page, click the line that says **Logging in on**, then **Self-hosted**, and type your address.
3. Sign in. Bitwarden now offers to save and fill in passwords.
## Backups
Your passwords are part of the [Backups](page:backups) of OneClickarr. Set one up before you trust it with everything.
# Do more with it
## Invite people and get password hints
Fill in **Outgoing e-mail** in the [settings](page:settings) of OneClickarr once. Vaultwarden can then send invitations and hints.
## Bring your passwords along
Export them from your browser as a CSV file. In Vaultwarden, open **Tools**, then **Import data**. Delete the file afterwards, because everyone could read it.
## Share passwords with your family
1. Press **New organization**, give it a name, for example "Home", and pick the free plan.
2. Invite the others with their e-mail address, and confirm them once they joined.
3. When you save a password, choose your organization as the owner. Everyone in it sees it.
What you do not share stays yours alone.
## Make it even safer
- Switch on **Two-step login** in the settings under **Security**. You then need your phone to sign in on a new device. Print the recovery code.
- Use the **Generator** for every new password. You never have to remember it.
- **Emergency access** lets somebody you trust get in after some days, if something happens to you.
## Without internet
The app and the extension keep a locked copy, so you can read your passwords when the server is off. Only new ones have to wait.
# When you need help
## If something goes wrong
- **It does not sign in, but the password is right.** Look at the line **Logging in on**. It has to be your own address, not bitwarden.com.
- **The browser warns that the connection is not private.** This device does not know your server yet. Press **Set up a device** under [Settings, Network](#/settings/network/seal).
- **The Bitwarden app says it can't connect.** The same reason: set up that phone first. Then type the whole address, with `https://` in front and the number behind it.
- **A new password is missing on the phone.** Open the settings of the app and sync by hand.
- **The master password is gone.** Nobody can open the vault. If a browser is still signed in, export everything there right now.
