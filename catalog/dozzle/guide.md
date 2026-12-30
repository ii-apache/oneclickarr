# Start here
## What it does
Every app writes down what it does and what goes wrong. That is called a log. Dozzle shows all logs in one place, and tells you when an app has a serious problem.
## First look
1. [Open Dozzle](app:/) and sign in with your app login.
2. On the left are all containers of this computer. The ones from OneClickarr start with `oneclickarr-`.
3. Click one, and you read what it writes down, live. The newest line is at the bottom.
## Its messages
Dozzle watches all logs for two things, and sends them to your phone through ntfy:
- **A serious error.** An app wrote down a line of the kind "fatal", which means it could not go on. You get at most one message per hour and app.
- **Ran out of memory.** Linux had to stop a container, because the computer had no memory left.
They only come when you have [ntfy](page:app/ntfy). You find both under **Notifications** in Dozzle, where you can switch them off or add your own.
## Good to know
- Dozzle can only read. It has no buttons to stop or change your apps, because OneClickarr leaves them off.
- It keeps nothing itself. A container that is deleted takes its log with it.
- Dozzle normally sends a few numbers about its use to its makers. OneClickarr switched that off.
# Do more with it
## Find out why an app does not work
1. Click the app on the left.
2. Press `Ctrl` and `F`, and type `error`. On a phone, use the magnifier in the menu.
3. Read the last lines before the app stopped. They usually name the problem.
4. Copy one line into the search of the website of the app. Somebody mostly had the same problem before.
Not every line with "error" is bad. Many apps write one down when a website was slow for a moment, and simply try again.
## The widget on your Status page
It shows both rules, how often they happened, and when they did last. Green means quiet. You can add or remove it with **Edit & Arrange** on the [Status page](page:).
# When you need help
## If something goes wrong
- **The list on the left is empty.** Restart Dozzle with the three dots on [its page](page:app/dozzle).
- **A log is empty.** Some apps write into files of their own. The guide of that app says where.
- **Too many messages.** Open **Notifications** in Dozzle, and switch the rule off. The widget then says "Off".
