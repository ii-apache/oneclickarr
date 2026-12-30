# Start here
## What it does
Portainer shows all containers of this computer, with every detail.
## Do you need it?
Usually not. OneClickarr does the same for its apps with fewer buttons. Portainer is for people who also run containers of their own.
## First look
1. [Open Portainer](app:/) and sign in with your app login.
2. Click **local**, then **Containers**. The ones from OneClickarr start with `oneclickarr-`.
## Please be careful
- Look, but do not change the containers from OneClickarr here. It would undo your change the next time it starts them.
- Whoever has this password can control the whole computer. Never open Portainer to the internet.
# Do more with it
## What to look at
Open a container and you find three useful buttons:
- **Logs** shows what the app wrote. The last lines usually tell what is wrong.
- **Stats** shows how much memory and processor it uses right now.
- **Inspect** shows every setting, for people who know Docker.
## Words you will see
- **Image:** the downloaded program. A container is an image that runs.
- **Volume:** a place where a container keeps its files.
- **Network:** which containers can talk to each other.
- **Stack:** several containers that belong together.
## Clean up
Under **Images**, some are marked as **Unused**. They can go, and Docker downloads them again when they are needed. Do not remove volumes unless you know what is in them.
# When you need help
## If something goes wrong
- **"Timed out for security purposes".** Restart Portainer with the three dots on [its page](page:app/portainer), and open it right after.
- **You changed a container and it broke.** If it is one from OneClickarr, press **Fix it** on its page here. It puts back the right settings.
