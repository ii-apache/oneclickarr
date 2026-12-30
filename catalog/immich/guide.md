# Start here
## What it does
Immich keeps the photos and videos of your phone on your own computer, and finds them again: by person, by place, or by what is in the picture.
## First look
[Open Immich](app:/) and sign in. This app uses an e-mail address as the name, which is shown on [its page](page:app/immich) here.
## Back up your phone
1. Install the app **Immich** on your phone.
2. Type the address you see when Immich is open in your browser, and sign in.
3. Press the cloud at the top right, choose the albums to back up, and switch the backup on.
4. Leave the phone on the charger with the app open for the first time. Thousands of photos take a few hours.
## Good to know
- Immich needs about 6 GB of memory. On a small computer, leave it out.
- This is one copy of your photos. Keep a second one somewhere else, for example on a USB drive. They are in the folder `photos` in your main folder.
- To see your photos away from home, use [Tailscale](guide:tailscale).
# Do more with it
## Find things
Type what you are looking for, for example "dog on the beach". The first days this is slow, because Immich looks at every photo once.
## Use it together
- **An album:** make one, press the share button and add people. They can add their own photos to it, for example from a holiday.
- **A partner:** under your picture, **Account Settings**, then **Partner Sharing**, you can show all your photos to one person, and the other way round.
- **A link** works for people without an account, but only if they can reach your server.
## Who is in the picture?
Open **Explore**. Immich found the faces already. Click one and type the name. When a person is there twice, give both the same name, and it offers to put them together.
## Photos you already have on a computer
1. Open Immich in the browser and drag the photos onto the page, or press **Upload**.
2. For thousands of photos, do one folder after the other, and leave the page open.
Photos that are there already are left out, so nothing comes twice.
## Make room on the phone
When the backup is done, a photo shows a cloud with a check mark. Only then is it safe to delete it from the phone. The app can do that for you, look for **Free up space**. Make sure that your [Backups](#/backups) include your photos first.
## Deleted by mistake?
Open **Trash**. Photos stay there for 30 days.
# When you need help
## If something goes wrong
- **The backup stops when the phone is locked.** On an iPhone, open **Settings**, **General**, **Background App Refresh** and allow Immich. On Android, allow it to run without battery optimization.
- **The app says that the versions do not match.** Update Immich here and the app on the phone. After a big update, the app store can take a few days.
- **It is very slow after the first upload.** It looks for faces and makes small pictures. Leave it alone for a night.
- **A photo has the wrong date.** Open it, press the **i**, and change the date there.
