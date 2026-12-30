## What it does
Besides the password, Nextcloud asks for a number from your phone. Somebody who knows your password then still can't get in.
## Install
1. Press **Add** at the top of this page. It is ready after a few seconds.
## Switch it on for yourself
1. Install an app that makes codes on your phone, for example Aegis or Google Authenticator. [Vaultwarden](guide:vaultwarden) can do it too.
2. [Open Nextcloud](app:/settings/user/security), click your picture, then **Personal settings**, then **Security**.
3. Tick **Enable TOTP**, scan the square with your phone and type the code it shows.
4. Press **Generate backup codes** and keep them somewhere safe. They let you in if you lose the phone.
## If something goes wrong
- **The code is not accepted.** The clock of the phone or of this computer is wrong. Switch on the automatic time on both. A code also changes every 30 seconds.
- **Your phone is lost.** Use one of the backup codes. Without them, somebody with administrator rights has to switch the second step off for you.
- **A phone or program can't sign in any more.** They need an app password now. Make one on the same **Security** page.
