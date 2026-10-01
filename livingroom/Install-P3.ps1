# Run as administrator to allow the paired remote on the private home LAN.
# Does not start a browser, change Windows logins, or install a logon task.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$node = (Get-Command node.exe).Source
$ruleName = 'JarvisLivingRoom-18140'
if (-not (Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue)) {
  New-NetFirewallRule -Name $ruleName -DisplayName 'Jarvis Living Room (private home LAN)' -Direction Inbound -Action Allow -Program $node -Protocol TCP -LocalPort 18140 -RemoteAddress LocalSubnet -Profile Private | Out-Null
}
$desktop = [Environment]::GetFolderPath('CommonDesktopDirectory')
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop 'Jarvis Living Room.lnk'))
$shortcut.TargetPath = Join-Path $root 'Start Jarvis.cmd'
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'Living-room streaming launcher and paired phone remote'
$shortcut.Save()
Write-Output 'Installed Jarvis Living Room desktop shortcut and private-LAN firewall rule.'
