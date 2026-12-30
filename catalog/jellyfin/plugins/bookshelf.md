## What it does
Jellyfin can show your e-books and audiobooks too, with title, author and cover.
## Do you need it?
Only if you want your books inside Jellyfin. For reading, [Kavita](guide:kavita) is nicer, and for listening [Audiobookshelf](guide:audiobookshelf).
## Install
1. Press **Add** at the top of this page. OneClickarr installs it and starts Jellyfin again, which takes about a minute.
## Add your books
1. [Open Jellyfin](app:/web/#/dashboard/libraries), go to **Dashboard**, then **Libraries**, and press **Add Media Library**.
2. Pick **Books** as the content type.
3. Press the plus next to **Folders**, choose `/data/media/books` and press **OK** twice.
If that folder is not in the list, your books are kept somewhere Jellyfin can't see.
## If something goes wrong
- **A book does not open.** Jellyfin reads EPUB, PDF and comic files. A Kindle file has to be changed to EPUB first, for example with [Calibre](https://calibre-ebook.com).
- **Books have no cover.** Put a picture named `cover.jpg` next to the book, and give each book a folder of its own.
