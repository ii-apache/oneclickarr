# Start here
## What it does
Normally a company answers the question "where is this website?" and could keep a list of what you visit. Unbound asks the internet's own address books instead, one small piece at a time.
## Nothing to do
OneClickarr already told AdGuard Home to use it. To check:
1. Open AdGuard Home, then **Settings**, then **DNS settings**.
2. The first field shows `unbound:53`. Press **Test upstreams** at the bottom. It should say that it works.
## Good to know
- The first visit to a website can be a little slower. After that it remembers the answer.
- If Unbound ever stops, AdGuard Home asks Quad9 instead, a non-profit from Switzerland, so your internet goes on.
- If you remove Unbound, AdGuard Home goes back to what it used before.
# Do more with it
## Why it is more private
Without Unbound, one company sees every website name you ask for. With it, the question is split: one computer hears only `.com`, the next only the name of the website. Nobody but your internet provider could still see the whole. If you want to hide it from them too, use a VPN.
## Is it working?
1. Open a website you never visited before.
2. In AdGuard Home, open **Query Log** and click the newest line. It shows which server gave the answer, and that is Unbound.
# When you need help
## If something goes wrong
- **Some websites do not open.** Try them on a phone with mobile data. If they open there, press **Restart** behind the three dots on [its page](page:app/unbound).
- **Everything is slow for a minute after a restart.** That is normal. It forgot all answers and learns them again.
- **It never works.** Some internet providers do not allow this kind of question. Remove Unbound, and AdGuard Home uses another way.
