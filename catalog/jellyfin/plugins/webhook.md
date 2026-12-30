## What it does
It can send a message to your phone when a new movie arrives. The easiest way is with [ntfy](guide:ntfy), so install that first.
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
## Send new movies to your phone
1. [Open Jellyfin](app:/web/#/dashboard/plugins), go to **Dashboard**, then **Plugins**, and click **Webhook**.
2. Press **Add Generic Destination**.
3. Type `http://ntfy/jellyfin` as **Webhook Url**.
4. Tick **Item Added**, and below it **Movies** and **Episodes**.
5. Type `{{Name}} is ready to watch` as **Template** and press **Save**.
6. In the ntfy app on your phone, subscribe to the topic `jellyfin`.
## Other places than ntfy
The same page has a button for **Discord** and for some other services. For Discord, make a webhook in the settings of your channel, under **Integrations**, and paste its address.
## If something goes wrong
- **No message.** Add a movie and wait ten minutes. The plugin waits until Jellyfin knows the title and picture.
- **Far too many messages.** A new show sends one for each episode. Take away the tick at **Episodes** and take **Seasons** instead.
- **Strange text.** The template has to be exactly as shown above, with two curly brackets on each side.
