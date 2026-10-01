param(
  [Parameter(Mandatory=$true)][string]$MiniHost,
  [Parameter(Mandatory=$true)][string]$MiniHostKey,
  [string]$MiniUser = 'chris'
)
$ErrorActionPreference = 'Stop'
$configDir = Join-Path $env:ProgramData 'JarvisLivingRoom'
New-Item -ItemType Directory -Force $configDir | Out-Null
$keyDir = Join-Path $env:USERPROFILE '.ssh'
New-Item -ItemType Directory -Force $keyDir | Out-Null
$keyFile = Join-Path $keyDir 'jarvis_livingroom'
$sshBinary = (Get-Command ssh.exe).Source
$keygen = Join-Path $env:WINDIR 'System32\OpenSSH\ssh-keygen.exe'
if (!(Test-Path $keyFile)) {
  & $keygen -t ed25519 -N '""' -f $keyFile -C 'jarvis-livingroom-scoped'
  if ($LASTEXITCODE -ne 0) { throw 'Cannot create the scoped lights key.' }
}
# The private key stays with the Windows account running this installer.
& icacls $keyFile /inheritance:r /grant:r "$($env:USERNAME):(F)" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Cannot protect the lights key.' }
$knownHostsFile = Join-Path $configDir 'mini_known_hosts'
[IO.File]::WriteAllText($knownHostsFile, "$MiniHost $MiniHostKey`n", [Text.UTF8Encoding]::new($false))
$config = @{sshBinary=$sshBinary;sshHost=$MiniHost;sshUser=$MiniUser;keyFile=$keyFile;knownHostsFile=$knownHostsFile}
[IO.File]::WriteAllText((Join-Path $configDir 'lights.json'), ($config | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
Write-Output 'Authorize this public key on the Mini with the restricted lights bridge command:'
Get-Content "$keyFile.pub"
