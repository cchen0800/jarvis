# One press: -Action volume_up. Or -Serve: stay open and press one key for
# each line on standard input, so a press does not pay for PowerShell's start
# and the compile below every time (browser.mjs volumeKey).
#
# -Serve also takes the volume as a number, for the phone's slider:
#   get      answers one line, "level N M": N is 0 to 100, M is 1 when muted
#   set N    sets the volume to N and answers the same line
# These two go to Windows' own volume for the speaker in use (Core Audio),
# the same number the taskbar shows. A key press answers nothing.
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
  # The volume as a number. If this does not compile on some Windows, the
  # keys above still work and "get" and "set" answer nothing.
  $level = $true
  try {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IJarvisEndpointVolume {
  int RegisterControlChangeNotify(IntPtr notify); int UnregisterControlChangeNotify(IntPtr notify);
  int GetChannelCount(out uint count);
  int SetMasterVolumeLevel(float db, ref Guid context);
  int SetMasterVolumeLevelScalar(float level, ref Guid context);
  int GetMasterVolumeLevel(out float db);
  int GetMasterVolumeLevelScalar(out float level);
  int SetChannelVolumeLevel(uint channel, float db, ref Guid context);
  int SetChannelVolumeLevelScalar(uint channel, float level, ref Guid context);
  int GetChannelVolumeLevel(uint channel, out float db);
  int GetChannelVolumeLevelScalar(uint channel, out float level);
  int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, ref Guid context);
  int GetMute([MarshalAs(UnmanagedType.Bool)] out bool mute);
}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IJarvisDevice {
  int Activate(ref Guid id, int context, IntPtr options, [MarshalAs(UnmanagedType.IUnknown)] out object made);
}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IJarvisDeviceEnumerator {
  int EnumAudioEndpoints(int flow, int state, out IntPtr devices);
  int GetDefaultAudioEndpoint(int flow, int role, out IJarvisDevice device);
}
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class JarvisDeviceEnumerator { }
public class JarvisLevel {
  // The speaker Windows plays through now, asked each time: the TV can be
  // unplugged and plugged back in while this stays open.
  static IJarvisEndpointVolume Speaker() {
    var all = (IJarvisDeviceEnumerator)(new JarvisDeviceEnumerator());
    IJarvisDevice device;
    // 0, 0: the speaker (not a microphone) that the volume keys turn.
    Marshal.ThrowExceptionForHR(all.GetDefaultAudioEndpoint(0, 0, out device));
    Guid id = typeof(IJarvisEndpointVolume).GUID; object made;
    Marshal.ThrowExceptionForHR(device.Activate(ref id, 23, IntPtr.Zero, out made));
    return (IJarvisEndpointVolume)made;
  }
  public static string Read() {
    var speaker = Speaker(); float level; bool mute;
    Marshal.ThrowExceptionForHR(speaker.GetMasterVolumeLevelScalar(out level));
    Marshal.ThrowExceptionForHR(speaker.GetMute(out mute));
    return "level " + (int)Math.Round(level * 100) + " " + (mute ? 1 : 0);
  }
  public static string Set(int percent) {
    var speaker = Speaker(); Guid none = Guid.Empty;
    float level = Math.Max(0, Math.Min(100, percent)) / 100f;
    Marshal.ThrowExceptionForHR(speaker.SetMasterVolumeLevelScalar(level, ref none));
    return Read();
  }
}
'@
  } catch { $level = $false }
  while ($null -ne ($line = [Console]::In.ReadLine())) {
    $name = $line.Trim()
    # One press that Windows refuses must not end the ones after it.
    if ($keys.ContainsKey($name)) { try { [JarvisVolume]::Press($keys[$name]) } catch {} }
    elseif ($level -and ($name -eq 'get' -or $name -match '^set (\d{1,3})$')) {
      # Every ask gets one line back, so the asker never waits on nothing.
      try {
        if ($name -eq 'get') { $said = [JarvisLevel]::Read() } else { $said = [JarvisLevel]::Set([int]$Matches[1]) }
      } catch { $said = 'level none' }
      [Console]::Out.WriteLine($said); [Console]::Out.Flush()
    }
  }
  exit 0
}
[JarvisVolume]::Press($keys[$Action])
