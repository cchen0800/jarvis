# Hides or shows the Windows taskbar (browser.mjs taskbar).
#   -Action hide   while Ultra scroll's feeds are on the TV
#   -Action show   when they go, and every time the server starts
#
# The TV's own window is full screen, so Windows keeps the taskbar under it.
# Ultra scroll's feeds are small windows, and with one of them in front
# Windows put the taskbar over the bottom of the TV (Chris, 2026-11-04: "the
# menu stuff pops up"). Nothing here is kept: a restart of Explorer or of
# Windows shows the taskbar again.
param([Parameter(Mandatory)][ValidateSet('hide','show')][string]$Action)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class JarvisTaskbar {
  [DllImport("user32.dll")] static extern IntPtr FindWindow(string cls, string name);
  [DllImport("user32.dll")] static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string name);
  [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int cmd);
  public static int Set(bool show) {
    int n = 0;
    IntPtr main = FindWindow("Shell_TrayWnd", null);
    if (main != IntPtr.Zero) { ShowWindow(main, show ? 5 : 0); n++; }
    IntPtr other = IntPtr.Zero;
    while ((other = FindWindowEx(IntPtr.Zero, other, "Shell_SecondaryTrayWnd", null)) != IntPtr.Zero) { ShowWindow(other, show ? 5 : 0); n++; }
    return n;
  }
}
'@
$n = [JarvisTaskbar]::Set($Action -eq 'show')
if ($n -eq 0) { throw 'No taskbar found. Run Jarvis from the signed-in desktop.' }
"$Action $n"
