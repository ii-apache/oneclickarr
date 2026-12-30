# Start here
OneClickarr can look the way you like. Change one color, or everything. All of it is in the settings under [Look](#/settings/look), and you see each change at once.
## The fastest way

1. Open [Look](#/settings/look).
2. Press one of the **ready-made looks**, such as Midnight or Print.
3. Go on from there. Every setting below can still be changed.

You don't like it? Press **Go back to the look before** at the top.
## What you can change

- **Style:** light or dark, colors, background, boxes, letters, text size, corners and the space around things.
- **Menu:** where it is, what is in it, the names, the order, and the page you see first.
- **Status page:** the box with notices, the date and the line under the name.
- **Apps and links:** another name, picture and color for each app, their order, and links of your own.
- **More:** a look for one device only, sharing a look, and starting over.
# Do more with it
## Use your own picture as background

1. Open [Look](#/settings/look) and press **Picture** at **Background**.
2. Choose a photo. It is made smaller by itself and stays on your server.
3. Set how strongly it shows. A little blur makes the text in front easier to read.
## Give an app another name

Press the three dots on an app and choose **Name and icon**. Your family may find "Movies" easier than "Jellyfin". The app itself does not change. Search still finds it under both names.
## Change one widget

1. Open the [Status page](#/) and press **Edit & Arrange**.
2. Press the pencil on a widget.
3. Give it a name or a color, and press **Save**.

In the same place you drag widgets, change their size, add new ones and remove the ones you don't need.
## The notices

Notices are a widget too, with a fixed size. Move the box anywhere, make it taller or wider, and scroll inside it.

- The **X** hides a notice that can wait. **Bring back hidden** at the bottom shows it again.
- The **trash can** deletes a notice for good. Press **Undo** if that was a mistake. A real problem comes back only when something about it changes, or when it was solved and happens again.
- The three dots hide or delete everything that can wait at once.

You don't want the box? Switch off **Notices** under [Status page](#/settings/look), or remove it like any other widget.
## Links to other pages

Your router, a camera or a website can stand next to your apps. Open [Apps and links](#/settings/look/links), press **Add a link** and type its address.
## Another look on your phone

Everything counts for all your devices. To make one different, open OneClickarr on that device and switch on [This device has its own look](#/settings/look/devices).
## Your own style sheet

If you know CSS, you can change any part of the page under [For experts](#/settings/look/code). It comes after everything else.
# When you need help
## Is it kept when the server restarts?

Yes. The look is saved on the server's disk, not in the browser. It is still there after a restart, a crash or a power cut. OneClickarr also keeps the version before, in case the disk damages a file. A nightly [backup](#/backups) has it too, except for your background picture after a move to a new computer.
## Something can't be read any more

1. Add `/?plain` to the end of the address, for example `http://server:8484/?plain`. You see OneClickarr without your changes.
2. Open [Look, More](#/settings/look/reset).
3. Press **Everything back to standard**.

Your apps, their settings and the places of your widgets stay as they are.
## If something goes wrong

- **A change is not there on another device.** That device may have a look of its own. Switch it off under More.
- **The picture is refused.** Use a JPEG, PNG or WebP file. Some phones make HEIC photos, which not every browser can open.
- **A page is missing in the menu.** Switch it on again under [Menu](#/settings/look/places). Search finds it too.
