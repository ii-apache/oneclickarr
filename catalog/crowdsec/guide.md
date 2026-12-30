# Start here
## What it does
Everything that can be reached from the internet gets attacked, mostly by programs that try every address in the world. CrowdSec reads who tries to get in, and locks that address out for four hours. With the list of known attackers, most of them never get a single try.
## Do you need it?
- **Yes,** if your apps have [easy addresses](page:app/proxy) that work from outside, or if you opened a port in your router.
- **Not really,** if you only use your apps at home or with [Tailscale](page:app/tailscale). It does no harm, but it has little to do.
## You can't lock yourself out
Your home network and Tailscale are let in before the list is even looked at. Nothing you do at home can lock you out, not even a wrong password a hundred times.
## What you see
The widget on your [Status page](page:) shows who is locked out, from which country, and what they tried. A few attacks a day are normal. They were always there, and now you see them.

Do you know somebody on the list, for example a friend who forgot the password? Press **Let in, and never block again**.
## Good to know
- It works in the firewall of Linux, next to the one you may already have, and changes nothing in yours.
- When you remove CrowdSec, its part of the firewall goes away with it. Everybody can knock again.
- It does not replace good passwords and [updates](page:settings/patches).
# Do more with it
## What it watches
- Sign-ins to this computer over SSH.
- Visits to the addresses in [Nginx Proxy Manager](page:app/proxy).
## What is shared
With **Block known attackers from the start**, your CrowdSec and thousands of others help each other. It sends the address of somebody who attacks you, the time, and which kind of attack it was. It does not send your files, your names, your passwords, or who else visits you. You get the list of all attackers in return.

If you don't want that, switch it off in [its settings](page:app/crowdsec/settings). Attackers are then locked out only after they tried something here.
## Messages
Choose in [its settings](page:app/crowdsec/settings) whether [ntfy](page:app/ntfy) gets one message a day, one for each attack, or none.
# When you need help
## If something goes wrong
- **"Sees attacks, but can't block them."** Its second part does not run. Press **Restart** on [its page](page:app/crowdsec).
- **It never blocks anybody.** Then nobody attacked you, or your apps can't be reached from outside. Both are good.
- **It does not start while the internet is away.** It has to fetch its rules first, and tries again by itself.
