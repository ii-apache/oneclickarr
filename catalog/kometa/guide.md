# Start here
## What it does
Plex shows your films as one long list. Kometa sorts them into collections with nice posters: what is popular right now, all parts of a film series, or everything that won an Oscar. It uses only what you have, and brings nothing new.
## Get your free key
Kometa asks The Movie Database (TMDb) which film belongs where. For that it needs a free key.
1. Make an account on [themoviedb.org](https://www.themoviedb.org/signup) and confirm the e-mail.
2. Open [the API page](https://www.themoviedb.org/settings/api) in your account settings there.
3. Ask for a key for personal use, and say "Kometa for my own media server" as the reason.
4. Copy the **API Key**. It has 32 letters and numbers. The long "Read Access Token" is something else.
5. Paste it when you install Kometa, or later in [its settings](page:app/kometa/settings).
## The first run
It starts by itself and takes from a few minutes to an hour, depending on how many films you have. After that it runs every night at 5 o'clock. The widget on your [Status page](page:) shows when it last ran.
In Plex, open **Movies** and then **Collections** at the top.
## Good to know
- It has no page of its own.
- It changes collections and posters in Plex, never your files.
- With [ntfy](page:app/ntfy), you get a message when something in it went wrong.
# Do more with it
## Choose your collections
In [its settings](page:app/kometa/settings) you can switch these on and off:
- **Popular right now**: what many people watch, from what you have.
- **Film series**: all parts of one series in the right order.
- **Prizes**: Oscars, Golden Globes, BAFTA and Emmys.
- **Show 4K and HDR on the posters**: a small label on each poster.
A collection needs at least two titles, or it is not made.
## Want more?
Kometa can do a lot more, such as collections by actor, decade or streaming service. Its settings are in the file `config.yml` in the folder of Kometa. As soon as you change this file yourself, OneClickarr leaves it alone, and the switches here have no effect any more.
# When you need help
## If something goes wrong
- **No collections.** Look at [its log](page:app/kometa/log). A wrong TMDb key is named there.
- **"Plex is not linked".** Open [Plex](page:app/plex) first and sign in to your Plex account.
- **Posters with labels you don't want.** Switch **Show 4K and HDR on the posters** off, and press **Run now** in the widget.
