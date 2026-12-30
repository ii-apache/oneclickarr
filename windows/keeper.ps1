# Runs hidden while you are signed in to Windows. It keeps OneClickarr running, lets the other devices at home reach it,
# and hands it the drives you plug in. It is started by the task "OneClickarr", see OneClickarr.cmd.
param([switch]$Once)
$Name = 'OneClickarr'
$Room = "\\wsl.localhost\$Name\run\oneclickarr-windows"
$Book = Join-Path $PSScriptRoot 'ports.txt'  # the numbers opened here, so that only those are ever closed again
$env:WSL_UTF8 = '1'
$anchor = $null; $told = @{}; $health = [datetime]::MinValue

function Tell($file, $text) {  # writes something for OneClickarr to read, only when it is new
  if ($told[$file] -eq $text -and (Test-Path "$Room\$file")) { return }
  try { [IO.File]::WriteAllText("$Room\$file", $text); $told[$file] = $text } catch { }
}

function Get-HomeAddress {  # the address of this computer at home: the card that leads to the router, not a VPN or a virtual one
  $ways = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object { $_.RouteMetric + $_.InterfaceMetric }
  foreach ($w in $ways) {
    $card = Get-NetAdapter -InterfaceIndex $w.InterfaceIndex -ErrorAction SilentlyContinue
    if ($card -and $card.HardwareInterface) {
      $a = Get-NetIPAddress -InterfaceIndex $w.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($a) { return $a.IPAddress }
    }
  }
  return ''
}

function Get-Opened {  # what this script opened before: @{ port = address inside }
  $out = @{}
  if (Test-Path $Book) { foreach ($l in Get-Content $Book) { $p, $to = $l -split ' '; if ($p -match '^\d+$') { $out[[int]$p] = $to } } }
  return $out
}

function Set-Ports($to, $want) {  # other devices reach Windows. Windows hands them on to OneClickarr, for these numbers only
  $had = Get-Opened; $now = @{}
  $taken = @{}
  foreach ($c in Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue) {
    if ($c.LocalAddress -in '0.0.0.0', '::' -and -not $had.ContainsKey([int]$c.LocalPort)) { $taken[[int]$c.LocalPort] = 1 }
  }
  foreach ($p in $want) {
    if ($taken.ContainsKey($p)) { continue }  # a program of Windows has it, and keeps it
    if ($had[$p] -ne $to) { netsh interface portproxy set v4tov4 listenport=$p listenaddress=0.0.0.0 connectport=$p connectaddress=$to | Out-Null }
    $now[$p] = $to
  }
  foreach ($p in $had.Keys) { if (-not $now.ContainsKey($p)) { netsh interface portproxy delete v4tov4 listenport=$p listenaddress=0.0.0.0 | Out-Null } }
  $list = @($now.Keys | Sort-Object)
  [IO.File]::WriteAllLines($Book, [string[]]@($list | ForEach-Object { "$_ $to" }))
  if ("$list" -ne "$(@($had.Keys | Sort-Object))") { Set-Wall $list }
  Tell 'closed' (@($want | Where-Object { $taken.ContainsKey($_) }) -join ' ')
}

function Set-Wall($list) {  # only at home (a private network), never on a public one
  Remove-NetFirewallRule -Name 'OneClickarr' -ErrorAction SilentlyContinue
  if ($list.Count) { New-NetFirewallRule -Name 'OneClickarr' -DisplayName 'OneClickarr' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $list -Profile Private, Domain | Out-Null }
}

function Get-Drives {  # the letters of drives that are ready: "D 3 Movies" (3: inside, 2: can be unplugged)
  $out = @()
  foreach ($v in Get-CimInstance Win32_LogicalDisk -ErrorAction SilentlyContinue) {
    if ($v.DriveType -in 2, 3 -and $v.Size -gt 0) { $out += "$($v.DeviceID[0]) $($v.DriveType) $($v.VolumeName)" }
  }
  return $out
}

function Get-Health {  # what Windows says about its disks, and the ones it keeps twice
  $out = @()
  foreach ($d in Get-VirtualDisk -ErrorAction SilentlyContinue) { $out += [pscustomobject]@{ name = "$($d.FriendlyName)"; kind = "$($d.ResiliencySettingName)"; health = "$($d.HealthStatus)"; how = "$($d.OperationalStatus)" } }
  foreach ($d in Get-PhysicalDisk -ErrorAction SilentlyContinue) { $out += [pscustomobject]@{ name = "$($d.FriendlyName)"; kind = 'disk'; health = "$($d.HealthStatus)"; how = "$($d.OperationalStatus)" } }
  foreach ($v in Get-Volume -ErrorAction SilentlyContinue) { if ($v.DriveLetter) { $out += [pscustomobject]@{ name = "$($v.DriveLetter)"; kind = 'volume'; health = "$($v.HealthStatus)"; how = "$($v.OperationalStatus)" } } }
  return ConvertTo-Json @($out) -Compress
}

while ($true) {
  try {
    if (-not $anchor -or $anchor.HasExited) {  # Windows puts Linux to sleep when nothing holds on to it
      $anchor = Start-Process wsl.exe -ArgumentList '-d', $Name, '-u', 'root', '--exec', '/opt/oneclickarr-app/windows/anchor.sh' -WindowStyle Hidden -PassThru
      $told = @{}
      Start-Sleep -Seconds 5
    }
    Tell 'address' (Get-HomeAddress)
    Tell 'drives' ((Get-Drives) -join "`n")
    if (((Get-Date) - $health).TotalMinutes -ge 10) { Tell 'health.json' (Get-Health); $health = Get-Date }
    $said = @(Get-Content "$Room\ports" -ErrorAction SilentlyContinue)
    if ($said.Count -ge 1) {
      $to = $said[0]; $want = @($said | Select-Object -Skip 1 | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ })
      if (Get-NetIPAddress -IPAddress $to -ErrorAction SilentlyContinue) {  # Linux has the same address as Windows ("mirrored"), so there is nothing to hand on
        if ("$want" -ne $told['wall']) {
          Remove-NetFirewallHyperVRule -Name 'OneClickarr' -ErrorAction SilentlyContinue
          if ($want.Count) { New-NetFirewallHyperVRule -Name 'OneClickarr' -DisplayName 'OneClickarr' -Direction Inbound -Action Allow -Protocol TCP -LocalPorts $want -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' | Out-Null }
          $told['wall'] = "$want"
        }
      } else { Set-Ports $to $want }
    }
  } catch { }  # the next round tries again
  if ($Once) { break }
  Start-Sleep -Seconds 10
}
