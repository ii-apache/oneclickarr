# Start here
## What it does
Your library for e-books. Drop a book in, and it gets a cover and a description. Read it in the browser, or send it to a Kindle or Kobo.
## Add your first book
1. Open [Files](page:files), then **Book inbox**, and press **Upload**. After a moment it disappears from there, because the app has moved it into its library.
2. [Open Calibre-Web](app:/) and sign in with your app login. The book is there, with a cover and a description.
You can also press **Upload books** at the top.
## Add many books at once
Put them all in the **Book inbox**. They are added one after the other, and each one disappears from the inbox when it is done. A few hundred books take some hours on a small computer.
## Good to know
- Only drop copies in the inbox, because files there are deleted after they were added.
- Its library lives in `media/books/Calibre`. Do not move files there by hand.
- [Kavita](guide:kavita) can show the same books and is nicer for reading in the browser.
# Do more with it
## Send books to a Kindle
1. Click your name at the top, and type your Kindle's mail address, which ends in `@kindle.com`. You find it on Amazon under **Manage Your Content and Devices**, then **Preferences**.
2. Fill in **Outgoing e-mail** in the [settings](page:settings) of OneClickarr once. Calibre-Web then sends from that address.
3. On Amazon, add that sending address to the approved list, on the same page.
4. Open a book and press **Send to eReader**.
## Better covers and descriptions
1. Open a book and press **Edit Metadata**.
2. Press **Fetch Metadata**, look through what was found, and click the best one.
3. Save.
## Shelves
Press **Create a Shelf** on the left, for example "For the holidays". Then open a book and add it to the shelf. A shelf can be only for you or for everybody.
## Read on a Kobo or with KOReader
- **Kobo:** open your profile and make a link for **Kobo Sync**. The page shows which line to change on the reader. Your books then appear on the Kobo like bought ones.
- **KOReader:** it can fetch books from the address with `/opds` behind it.
# When you need help
## If something goes wrong
- **A book stays in the inbox.** Its format is not known, or the file is broken. Look at [the log](page:app/calibre-web/log).
- **The Kindle does not get it.** Is the sending address on the approved list at Amazon? The file must be an EPUB and smaller than 25 MB for most mail accounts.
- **The same book is there twice.** Delete one of them in Calibre-Web, not in the folder.
