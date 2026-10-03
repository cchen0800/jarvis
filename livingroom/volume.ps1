# One press: -Action volume_up. Or -Serve: stay open and press one key for
# each line on standard input, so a press does not pay for PowerShell's start
# and the compile below every time (browser.mjs volumeKey).
param([ValidateSet('volume_up','volume_down','mute')][string]$Action,[switch]$Serve)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class JarvisVolume {
  [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public INPUTUNION data; }
  [StructLayout(LayoutKind.Explicit)] struct INPUTUNION {
    [FieldOffset(0)] public MOUSEINPUT mouse;
    [FieldOffset(0)] public KEYBDINPUT keyboard;
  }
  [StructLayout(LayoutKind.Sequential)] struct MOUSEINPUT {
    public int dx,dy; public uint mouseData,flags,time; public UIntPtr extra;
  }
  [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT {
    public ushort key,scan; public uint flags,time; public UIntPtr extra;
  }
  [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint count,INPUT[] inputs,int size);
  public static void Press(ushort key) {
    var inputs = new INPUT[2];
    inputs[0].type=1; inputs[0].data.keyboard.key=key;
    inputs[1].type=1; inputs[1].data.keyboard.key=key; inputs[1].data.keyboard.flags=2;
    if(SendInput(2,inputs,Marshal.SizeOf(typeof(INPUT))) != 2) throw new Exception("Windows did not accept the volume key. Run Jarvis from the signed-in desktop.");
  }
}
'@
$keys = @{volume_up=175;volume_down=174;mute=173}
if ($Serve) {
  while ($null -ne ($line = [Console]::In.ReadLine())) {
    $name = $line.Trim()
    # One press that Windows refuses must not end the ones after it.
    if ($keys.ContainsKey($name)) { try { [JarvisVolume]::Press($keys[$name]) } catch {} }
  }
  exit 0
}
[JarvisVolume]::Press($keys[$Action])
