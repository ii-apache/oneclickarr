@echo off
rem Installs OneClickarr on Windows. Double-click it. What it does, step by step, is in the README.
rem   OneClickarr.cmd /check    only looks whether it fits on this computer, and changes nothing
rem   OneClickarr.cmd /remove   takes everything away again
setlocal
set "OC_SELF=%~f0"
set "OC_ARGS=%*"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = [IO.File]::ReadAllText($env:OC_SELF); & ([scriptblock]::Create($t.Substring($t.IndexOf('#PS' + '>') + 4)))"
set "OC_END=%errorlevel%"
if not "%OC_END%"=="42" pause
exit /b %OC_END%
#PS>
# From here on it is PowerShell. It has to run with the old one that every Windows has (5.1).
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'  # otherwise wsl.exe answers in an encoding that nothing else uses
$Name = 'OneClickarr'
$Repo = 'ii-apache/oneclickarr'  # the project on GitHub. Without it, the file oneclickarr.tar.gz has to be next to this one
$Files = Join-Path $env:ProgramFiles 'OneClickarr'
$Linux = Join-Path $env:LOCALAPPDATA 'OneClickarr'
$Entry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\OneClickarr'
$Again = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
$words = @("$env:OC_ARGS" -split ' ' | Where-Object { $_ })

function Say($text = '') { Write-Host $text }
function Step($text) { Write-Host ''; Write-Host "  $text" -ForegroundColor Cyan }
function Leave($text, $code = 1) { Write-Host ''; Write-Host "  $text" -ForegroundColor Yellow; Write-Host ''; exit $code }

# Runs wsl.exe and gives back what it said. How it ended is in $script:Ended
function Wsl {
  $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  $said = & wsl.exe @args 2>&1 | ForEach-Object { if ("$_" -ne 'System.Management.Automation.RemoteException') { "$_" } }  # that is an empty line
  $script:Ended = $LASTEXITCODE; $ErrorActionPreference = $old
  return ($said -join "`n")
}
function Inside($text) { Wsl -d $Name -u root --exec sh -c $text }
function Ask($text) { return ((& wsl.exe -d $Name -u root --exec sh -c $text 2>$null) -join "`n") }  # only the answer, without what wsl.exe itself has to say
function Has-Linux { ((Wsl --list --quiet) -split "`n" | ForEach-Object { $_.Trim() }) -contains $Name }

# ---- Who is asking ----
$me = [Security.Principal.WindowsIdentity]::GetCurrent()
$who = ($words | Where-Object { $_ -like '/user:*' } | Select-Object -First 1) -replace '^/user:', ''
if (-not ([Security.Principal.WindowsPrincipal]$me).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) -and $words -notcontains '/check') {
  Say '  Windows asks for your permission now. OneClickarr needs it to add Linux and to open its page for your other devices.'
  try { Start-Process -FilePath $env:OC_SELF -ArgumentList (@($words) + "/user:$($me.User.Value)") -Verb RunAs } catch { Leave 'Without your permission nothing can be installed. Nothing was changed.' }
  exit 42
}
if ($who -and $who -ne $me.User.Value) {
  Leave 'You gave the password of another user. Linux on Windows belongs to one user, so OneClickarr would not start for you. Sign in to Windows as that user and open this file again. Nothing was changed.'
}

# ---- Taking it away ----
if ($words -contains '/remove') {
  Say ''; Say '  This takes OneClickarr away from this computer: its apps, their settings, and what is inside its Linux.'
  Say '  Movies and other files on your Windows drives stay. Files that you put inside OneClickarr itself are deleted.'
  if ((Read-Host '  Type REMOVE to go on') -cne 'REMOVE') { Leave 'Nothing was changed.' }
  Step 'Stopping it'
  Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
  Get-CimInstance Win32_Process -Filter "Name = 'powershell.exe'" | Where-Object { $_.CommandLine -like "*$Files\keeper.ps1*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Step 'Closing the numbers it opened'
  $book = Join-Path $Files 'ports.txt'
  if (Test-Path $book) { foreach ($l in Get-Content $book) { $p = ($l -split ' ')[0]; if ($p -match '^\d+$') { netsh interface portproxy delete v4tov4 listenport=$p listenaddress=0.0.0.0 | Out-Null } } }
  Remove-NetFirewallRule -Name $Name -ErrorAction SilentlyContinue
  if (Get-Command Remove-NetFirewallHyperVRule -ErrorAction SilentlyContinue) { Remove-NetFirewallHyperVRule -Name $Name -ErrorAction SilentlyContinue }
  if (Has-Linux) { Step 'Taking its Linux away'; Wsl --terminate $Name | Out-Null; $said = Wsl --unregister $Name; if ($script:Ended) { Leave "Windows did not take its Linux away: $said" } }
  Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) 'OneClickarr.url') -ErrorAction SilentlyContinue
  Remove-Item $Entry -Recurse -ErrorAction SilentlyContinue
  if (Test-Path $Linux) { Remove-Item $Linux -Recurse -Force -ErrorAction SilentlyContinue }
  Start-Process cmd.exe -ArgumentList '/c', "timeout /t 3 >nul & rmdir /s /q `"$Files`"" -WindowStyle Hidden
  Leave 'OneClickarr is gone. The Linux part of Windows itself (WSL) stays, because other programs may use it.' 0
}

# ---- Does it fit? Nothing is changed before all of this is fine ----
Say ''; Say '  OneClickarr for Windows'; Say '  Looking around first. Nothing is changed yet.'
$bad = @()
$win = [Environment]::OSVersion.Version
if ($win.Build -lt 19041) { $bad += "This Windows is too old (build $($win.Build)). It needs Windows 11, or Windows 10 from version 2004 on. Get it from Windows Update." }
$kind = "$env:PROCESSOR_ARCHITEW6432$env:PROCESSOR_ARCHITECTURE"
if ($kind -notmatch 'AMD64|ARM64') { $bad += 'This Windows is a 32-bit one. OneClickarr needs a 64-bit Windows.' }
$pc = Get-CimInstance Win32_ComputerSystem
$ram = [math]::Round($pc.TotalPhysicalMemory / 1GB)
if ($ram -lt 4) { $bad += "This computer has $ram GB of memory. OneClickarr on Windows needs at least 4 GB, and 8 GB is better." }
if ($pc.PartOfDomain -and $words -contains '/check') { Say '  [look]     This computer belongs to a company or school. They may not allow Linux on it.' }
$chip = @(Get-CimInstance Win32_Processor)[0]
if (-not $pc.HypervisorPresent -and $chip.VirtualizationFirmwareEnabled -eq $false) {
  $bad += 'Virtualization is switched off in this computer. Restart it, open its setup (often F2, F10 or Del while it starts), and switch on "Intel VT-x", "SVM" or "Virtualization". Then open this file again.'
}
$room = [math]::Floor((Get-PSDrive -Name $env:LOCALAPPDATA[0]).Free / 1GB)
if ($room -lt 15) { $bad += "Only $room GB is free on drive $($env:LOCALAPPDATA[0]):. OneClickarr and its apps need at least 15 GB there." }
$here = Split-Path $env:OC_SELF
$tar = @("$here\oneclickarr.tar.gz", "$Files\oneclickarr.tar.gz") | Where-Object { (Test-Path $_) -and ($_ -ne "$Files\oneclickarr.tar.gz" -or -not $Repo) } | Select-Object -First 1
if (-not $tar -and -not $Repo) { $bad += 'The file oneclickarr.tar.gz is missing. Unpack the whole download into one folder, and open OneClickarr.cmd there.' }
$busy = Get-NetTCPConnection -State Listen -LocalPort 8484 -ErrorAction SilentlyContinue | Where-Object { $_.LocalAddress -in '0.0.0.0', '::', '127.0.0.1', '::1' }
if ($busy -and -not (Has-Linux)) { $bad += 'Another program uses the number 8484, which the page of OneClickarr needs. Close that program first.' }
if ($bad.Count) { foreach ($b in $bad) { Say ''; Write-Host "  [problem]  $b" -ForegroundColor Yellow }; Leave 'OneClickarr can not be installed yet. Nothing was changed.' }
Say "  [ok]       Windows build $($win.Build), $ram GB of memory, $room GB free"
if ($words -contains '/check') { Leave 'OneClickarr fits on this computer. Open OneClickarr.cmd to install it.' 0 }

# ---- Its files, so that it also goes on after a restart ----
New-Item -ItemType Directory -Force $Files, $Linux | Out-Null
if ($env:OC_SELF -ne "$Files\OneClickarr.cmd") { Copy-Item $env:OC_SELF "$Files\OneClickarr.cmd" -Force }
if ($tar -and $tar -ne "$Files\oneclickarr.tar.gz") { Copy-Item $tar "$Files\oneclickarr.tar.gz" -Force }
elseif (-not $tar) {
  Step 'Downloading OneClickarr'
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $ProgressPreference = 'SilentlyContinue'  # its bar makes downloads many times slower
  try { Invoke-WebRequest -UseBasicParsing "https://github.com/$Repo/releases/latest/download/oneclickarr.tar.gz" -OutFile "$Files\new.tar.gz"; Move-Item "$Files\new.tar.gz" "$Files\oneclickarr.tar.gz" -Force }
  catch { if (-not (Test-Path "$Files\oneclickarr.tar.gz")) { Leave "The download did not work: $($_.Exception.Message) Is this computer online?" } }  # without a connection it goes on with the one from before
}

# ---- Linux on Windows ----
$found = (Wsl --version); $new = $script:Ended -eq 0 -and $found -match '(\d+)\.(\d+)\.(\d+)' -and [version]$Matches[0] -ge [version]'2.4.4'
if (-not $new) {
  Step 'Adding Linux to Windows. This takes a few minutes'
  $said = Wsl --install --no-distribution --web-download
  if ($script:Ended -ne 0) {  # an older Windows 10 does not know these words
    foreach ($f in 'Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform') { Enable-WindowsOptionalFeature -Online -FeatureName $f -All -NoRestart -WarningAction SilentlyContinue | Out-Null }
    $said = Wsl --update --web-download
  }
  $found = (Wsl --version); $new = $script:Ended -eq 0 -and $found -match '(\d+)\.(\d+)\.(\d+)' -and [version]$Matches[0] -ge [version]'2.4.4'
  if (-not $new) { $said = Wsl --update --web-download; $found = (Wsl --version); $new = $script:Ended -eq 0 -and $found -match '(\d+)\.(\d+)\.(\d+)' -and [version]$Matches[0] -ge [version]'2.4.4' }
}
$waits = (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')
$part = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform -ErrorAction SilentlyContinue
if ($part -and "$($part.State)" -eq 'EnablePending') { $waits = $true }
if (-not $new -or ($waits -and -not (Get-CimInstance Win32_ComputerSystem).HypervisorPresent)) {
  if ($words -contains '/again') { Leave "Windows still has no working Linux after the restart. It says: $said  Open Windows Update, install everything that waits there, and open OneClickarr.cmd again." }
  New-Item -Path $Again -Force -ErrorAction SilentlyContinue | Out-Null
  Set-ItemProperty -Path $Again -Name $Name -Value "`"$Files\OneClickarr.cmd`" /again"
  Say ''; Write-Host '  Windows has to restart once to finish this. The installation goes on by itself after you sign in again.' -ForegroundColor Green
  if ((Read-Host '  Save your work first. Restart now? [Y/n]') -match '^(y.*)?$') { Restart-Computer -Force }
  Leave 'Restart when it suits you. The installation goes on then.' 0
}

if (-not (Has-Linux)) {
  Step 'Getting a small Linux of its own for OneClickarr. This takes a few minutes'
  $said = Wsl --install Ubuntu-24.04 --name $Name --location "$Linux\linux" --no-launch --web-download
  if (-not (Has-Linux)) { Leave "Windows could not add it: $said" }
}
$conf = "[boot]`nsystemd=true`n[automount]`nenabled=true`noptions=metadata,uid=1000,gid=1000,umask=002`n[user]`ndefault=root`n[interop]`nappendWindowsPath=false`n[network]`nhostname=oneclickarr`n"
$old = Ask 'cat /etc/wsl.conf 2>/dev/null'
if (($old -replace "`r", '').Trim() -ne $conf.Trim()) {
  $safe = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($conf))
  Inside "echo $safe | base64 -d > /etc/wsl.conf" | Out-Null
  Wsl --terminate $Name | Out-Null
}
Step 'Starting it'
$up = Ask 'for i in $(seq 60); do s=$(systemctl is-system-running 2>/dev/null); case "$s" in running|degraded) echo up; exit 0;; esac; sleep 1; done; echo "$s"'
if ($up -notmatch 'up') { Leave "Its Linux did not start as it should ($up). Restart Windows and open OneClickarr.cmd again." }

# ---- OneClickarr ----
Step 'Installing OneClickarr. This takes 5 to 10 minutes the first time'
$from = "$Files\oneclickarr.tar.gz" -replace '\\', '/'
$said = Inside "set -e; mkdir -p /opt/oneclickarr-app.new; rm -rf /opt/oneclickarr-app.new/*; tar xzf `"`$(wslpath '$from')`" -C /opt/oneclickarr-app.new --strip-components=1; if [ -f /opt/oneclickarr-app/.env ]; then cp -p /opt/oneclickarr-app/.env /opt/oneclickarr-app.new/.env; fi; rm -rf /opt/oneclickarr-app; mv /opt/oneclickarr-app.new /opt/oneclickarr-app; chmod +x /opt/oneclickarr-app/install.sh /opt/oneclickarr-app/windows/anchor.sh"
if ($script:Ended) { Leave "Its files could not be unpacked: $said" }
Inside '/opt/oneclickarr-app/windows/anchor.sh once' | Out-Null
$ErrorActionPreference = 'Continue'; $quiet = $false  # its last lines name the address inside Linux, which is of no use here
& wsl.exe -d $Name -u root --exec sh -c 'cd /opt/oneclickarr-app && ./install.sh --yes 2>&1' | ForEach-Object { if ("$_" -match 'is running') { $quiet = $true }; if (-not $quiet -and "$_") { Say "    $_" } }
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE) { Leave 'OneClickarr could not be installed. The lines above say why. Open OneClickarr.cmd again to go on from here.' }
$code = (Ask 'test -f /opt/oneclickarr/page/account.json || sed -n "s/^ONECLICKARR_CODE=//p" /opt/oneclickarr-app/.env').Trim()

Step 'Making sure that it always runs'
[IO.File]::WriteAllText("$Files\keeper.ps1", (Ask 'cat /opt/oneclickarr-app/windows/keeper.ps1'))
$do = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Files\keeper.ps1`""
$when = New-ScheduledTaskTrigger -AtLogOn -User $me.Name
$as = New-ScheduledTaskPrincipal -UserId $me.Name -LogonType Interactive -RunLevel Highest
$how = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName $Name -Action $do -Trigger $when -Principal $as -Settings $how -Description 'Keeps OneClickarr running and lets your other devices reach it.' -Force | Out-Null
Stop-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName $Name
[IO.File]::WriteAllText((Join-Path ([Environment]::GetFolderPath('Desktop')) 'OneClickarr.url'), "[InternetShortcut]`r`nURL=http://localhost:8484/`r`n")
New-Item -Path $Entry -Force | Out-Null
foreach ($p in @{ DisplayName = 'OneClickarr'; UninstallString = "`"$Files\OneClickarr.cmd`" /remove"; InstallLocation = $Files; Publisher = 'OneClickarr' }.GetEnumerator()) { Set-ItemProperty -Path $Entry -Name $p.Key -Value $p.Value }
foreach ($p in 'NoModify', 'NoRepair') { Set-ItemProperty -Path $Entry -Name $p -Value 1 -Type DWord }

$home_ = ''
foreach ($w in Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object { $_.RouteMetric + $_.InterfaceMetric }) {
  if (-not $home_ -and (Get-NetAdapter -InterfaceIndex $w.InterfaceIndex -ErrorAction SilentlyContinue).HardwareInterface) { $home_ = (Get-NetIPAddress -InterfaceIndex $w.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress }
}
Say ''; Write-Host '  OneClickarr is running.' -ForegroundColor Green; Say ''
Say '  On this computer:   http://localhost:8484'
if ($home_) { Say "  On other devices:   http://${home_}:8484" }
if ($code) { Say "  Setup code:         $code" }
Say ''
Say '  It runs while you are signed in to Windows, and starts by itself when you sign in.'
$net = Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object { "$($_.NetworkCategory)" -eq 'Public' }
if ($net) { Say "  Windows treats your network as a public place, so other devices can't open the page yet. If you are at home: Settings, Network & internet, your network, then choose Private network." }
Start-Process 'http://localhost:8484/'
exit 0
