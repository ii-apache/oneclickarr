# Start here
## What it does
Lingarr translates subtitles. That helps when there are none in your language.
## Before you install
Pick the language you want, and the language your subtitles already have. English is the usual choice, because English subtitles exist for almost everything.
## Translate something
1. [Open Lingarr](app:/) and sign in with your app login. The first look at your library takes a few minutes.
2. Click **Movies** or **TV Shows**. Each title shows the subtitles it has.
3. Click the language next to a title and pick the one to translate into. It is done after a few minutes.
4. The new subtitle shows up in Jellyfin after its next scan.
## Do it by itself
1. In Lingarr, open **Settings**, then **Automation**.
2. Set **Automated translation** to **Enabled**. It translates a few each night.
## Good to know
- The text of the subtitles goes to the company you picked.
- These free translators sometimes say no for a while when there is a lot to do. Lingarr tries again later.
- It is a machine translation, so expect a funny sentence now and then.
# Do more with it
## Which translator to pick
- The free ones, such as Google and Bing, are fine for everyday use. You change between them in the [Settings](page:app/lingarr/settings) here.
- DeepL and the AI services understand jokes and slang better. They need a key from their website and can cost money. You find them in Lingarr itself, under **Settings**.
## How it works with Bazarr
[Bazarr](guide:bazarr) looks for subtitles made by people, which are always better. Let it try first, and use Lingarr for the rest.
# When you need help
## If something goes wrong
- **A translation fails.** Free services stop after too many questions. Wait an hour, or pick another translator.
- **A title shows no subtitles.** Lingarr can only translate subtitles that are a file of their own next to the video. Let Bazarr get one in English first.
- **The new subtitle is out of step.** It has the times of the original. Repair the original in Bazarr, then translate again.
