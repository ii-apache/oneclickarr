## What it does
A calendar for you and your family, the same on every phone and computer.
## Install
1. Press **Add** at the top of this page. It is ready after a few seconds.
2. [Open Nextcloud](app:/apps/calendar) and click the calendar at the top.
3. Click a day to add your first event.
## Share it with your family
1. Click the pencil next to a calendar on the left.
2. Type the name of another Nextcloud user. Tick **can edit** if they may change it.
## On your phone
- **iPhone and iPad:** open **Settings**, then **Apps**, **Calendar**, **Calendar Accounts**, **Add Account**, **Other**. Choose the CalDAV account, and fill in the address of Nextcloud, your username and your app password.
- **Android:** install the app **DAVx5** and the Nextcloud app. In the Nextcloud app, open **Settings** and press **Sync calendar & contacts**.
## Invite somebody
Open an event and add people under **Attendees**. They get an e-mail, if [outgoing e-mail](#/settings/mail) is set up.
## Bring your old calendar along
Export it from Google or iCloud as a file that ends in `.ics`. In Calendar, open the settings at the bottom left and import it.
## Good to know
Phones often insist on a secure address that starts with https. [Tailscale](guide:tailscale) or [Nginx Proxy Manager](guide:proxy) can give you one.
## If something goes wrong
- **The phone does not connect.** Make an app password: in Nextcloud, click your picture, then **Personal settings**, then **Security**, and use it in place of your password. You have to do that when two-step sign-in is on.
- **Events are an hour off.** Check the time zone in the settings of the calendar and on the phone.
- **No reminders.** Each reminder is set in the event. The phone rings only after it has fetched the calendar.
