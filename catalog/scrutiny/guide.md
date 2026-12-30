# Start here
## What it does
Every drive keeps notes about its own health. Scrutiny reads them once a day and warns you before a drive dies.
## First look
1. [Open Scrutiny](app:/). It lists the drives in this computer, also NVMe drives. The first check can take a few minutes.
2. **Passed** means that all is well. Click a drive for its temperature, age and details.
3. The Status page of OneClickarr shows the same: how many drives there are and which ones passed.
## When a drive says "Failed"
1. Do not panic, but copy what is important to another drive today.
2. Click the drive and look at which line is red. **Reallocated sectors** or **Pending sectors** that go up mean that the drive is wearing out.
3. Plan to replace it.
## Good to know
- Most USB drives and virtual computers do not tell anything about their health, so they are missing here.
- A healthy drive can still die without warning. Only a second copy of your files helps against that.
# Do more with it
## What the values mean
- **Temperature:** up to 45 °C is fine for a hard drive, and up to 70 °C for an SSD.
- **Reallocated sectors:** broken spots that the drive replaced. A few that stay the same are fine.
- **Pending sectors:** spots that could not be read. This should be 0.
- **Power on hours:** how long it has run. 40,000 hours are about four and a half years.
- **Percentage used:** how much of its life an SSD has used up.
## Why it can say "Failed" when the drive says "Passed"
Drives are very optimistic about themselves. Scrutiny also compares the values with those of thousands of drives that really died, so it warns earlier. Look at the red line, and check once a week whether its number goes up.
## Help a drive to live longer
- Keep it cool. A small fan does a lot.
- Do not move the computer while it is running.
- Leave some room. An SSD that is always full wears out faster.
# When you need help
## If something goes wrong
- **A drive is missing.** Its widget on the [Status page](page:) names the drive and says why. Many USB boxes and RAID cards do not pass on the health of the drives in them.
- **The values are old.** It looks once a day. To hurry it up, press **Check now** in its widget on the [Status page](page:).
