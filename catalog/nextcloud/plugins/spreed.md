## What it does
Chat and video calls with your family, over your own server. Its name in Nextcloud is **Talk**.
## Install
1. Press **Add** at the top of this page. It is ready after a few seconds.
2. [Open Nextcloud](app:/apps/spreed) and click the speech bubble at the top.
3. Press the plus, pick a person and write to them.
## On your phone
1. Install the app **Nextcloud Talk** and sign in with the address of your Nextcloud.
## Video calls
They only work over a secure address that starts with https, because browsers block the camera otherwise. See [Nginx Proxy Manager](guide:proxy).
## Talk to people without an account
Make a new conversation and allow guests. Send them the link, and they only type a name. They need to reach your server, so this works at home or over [Tailscale](guide:tailscale).
## If something goes wrong
- **You hear or see nobody in a call.** Did the browser ask for the camera and microphone? Allow both. It only asks on an address with a lock.
- **A call between two homes does not start.** The networks can't find each other directly. Use Tailscale on both sides.
- **With more than four people it stutters.** Switch some cameras off. Large calls need an extra server.
