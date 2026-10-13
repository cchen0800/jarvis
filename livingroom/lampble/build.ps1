# Build lampble.exe on the living room PC, in the folder this script is in.
# It uses the compiler Windows already has. Run it after a copy of this folder:
#   powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1
$d = $PSScriptRoot
$fw = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$md = 'C:\Windows\System32\WinMetadata'
$facade = (Get-ChildItem C:\Windows\Microsoft.NET\assembly\GAC_MSIL\System.Runtime -Recurse -Filter System.Runtime.dll | Select-Object -First 1).FullName
$interop = (Get-ChildItem C:\Windows\Microsoft.NET\assembly\GAC_MSIL\System.Runtime.InteropServices.WindowsRuntime -Recurse -Filter *.dll | Select-Object -First 1).FullName
& "$fw\csc.exe" /nologo /target:exe /platform:x64 /out:"$d\lampble.exe" /r:"$md\Windows.Devices.winmd" /r:"$md\Windows.Foundation.winmd" /r:"$md\Windows.Storage.winmd" /r:"$facade" /r:"$interop" "$d\lampble.cs" 2>&1 | Select-Object -First 25
Get-ChildItem "$d\lampble.exe" -ErrorAction SilentlyContinue | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize | Out-String
