# Run as administrator. Starts the living room server when the TV's Windows
# user signs in, so a power cut needs no ssh (Chris asked for it, 2026-10-03).
# The task starts nothing if a server already runs. To remove the task:
#   Unregister-ScheduledTask -TaskName JarvisLivingRoom -Confirm:$false
param([string]$User = 'SHERWOOD\cchen')
$ErrorActionPreference = 'Stop'
$app = $PSScriptRoot
# The same start that restart-jarvis-livingroom.ps1 uses: hidden, with the
# logs in the app folder.
$cmd = "if (-not (Get-CimInstance Win32_Process | Where-Object { `$_.Name -eq 'node.exe' -and `$_.CommandLine -like '*server.mjs*' })) { Start-Process -FilePath node -ArgumentList 'server.mjs','--open-tv' -WorkingDirectory '$app' -WindowStyle Hidden -RedirectStandardOutput '$app\server.log' -RedirectStandardError '$app\server.err.log' }"
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"$cmd`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
# The server must run in that user's desktop session, or the browser opens
# with the wrong profile and no window on the TV.
$principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName 'JarvisLivingRoom' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Starts the Jarvis living room server and the TV page at sign-in.' -Force | Out-Null
Write-Output "Installed the JarvisLivingRoom task. It runs when $User signs in."
