# Start here
## What it does
Bindery does for books what Radarr does for movies: you name an author or a book, and it finds it, downloads it and puts it in the right folder.
## Before you start
Bindery needs somewhere to search and something to download with. Install [Prowlarr](guide:prowlarr) and one of [SABnzbd](guide:sabnzbd) or [qBittorrent](guide:qbittorrent). OneClickarr connects them.
## Follow an author
1. [Open Bindery](app:/) and sign in with your app login.
2. Press **Add Author**, type a name and pick the right person.
3. Their books show up. Mark the ones you want, or let it follow everything new.
4. Bindery searches for them and files what it finds in your Books and Audiobooks folders.
## Read and listen
E-books show up in [Kavita](guide:kavita), audiobooks in [Audiobookshelf](guide:audiobookshelf).
# Do more with it
## Only one book
Press **Add Book** instead of adding the whole author. Bindery then looks for this one only.
## Pick a download yourself
Open the book and search. You see everything that was found, with its size and format. For reading, take an EPUB. For listening, take M4B if there is one, because it is one file with chapters.
## Many books of one author
Popular authors have hundreds of entries: translations, box sets and special editions. Follow the author, but switch on only the books you want. The **Metadata Profile** also hides other languages.
# When you need help
## If something goes wrong
- **It finds the book, but takes the wrong one.** Remove the download with the blocklist, so it is not taken again, and pick another one yourself.
- **A download is done, but not filed.** Look at [the log](page:app/bindery/log). Often the file has a name that does not say which book it is.
- **An author is missing.** Try the name in English, or search for one of their books.
## Nothing is found?
- Prowlarr needs at least one site that has books.
- In Bindery, open **Settings**, then **Indexers**, and press the button that syncs with Prowlarr.
