# Writes Newsreel's AppUserModelID into its shortcuts (Start menu and Desktop). The app declares the same ID
# (desktop.APP_ID); with it on the shortcut, the taskbar button takes the shortcut's icon and pinning pins Newsreel,
# not pythonw.exe. It also points them at the current icon and names them Newsreel.lnk (the Start menu shows the
# file name; before 0.4 it was newsreel.lnk). Safe to run again.
param([string]$AppId = 'newsreel.desktop')
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class NewsreelLnk {
  [StructLayout(LayoutKind.Sequential, Pack = 4)] public struct PropertyKey { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Explicit)] public struct PropVariant {
    [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; [FieldOffset(16)] public IntPtr pad; }
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IPropertyStore {
    int GetCount(out uint c); int GetAt(uint i, out PropertyKey k); int GetValue(ref PropertyKey k, out PropVariant v);
    int SetValue(ref PropertyKey k, ref PropVariant v); int Commit(); }
  [ComImport, Guid("0000010b-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IPersistFile {
    int GetClassID(out Guid c); [PreserveSig] int IsDirty(); int Load([MarshalAs(UnmanagedType.LPWStr)] string f, uint m);
    int Save([MarshalAs(UnmanagedType.LPWStr)] string f, bool r); int SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string f);
    int GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string f); }
  [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink { }
  public static void SetAppId(string lnk, string id) {
    object link = new ShellLink();
    ((IPersistFile)link).Load(lnk, 2);
    var key = new PropertyKey { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
    var v = new PropVariant { vt = 31, p = Marshal.StringToCoTaskMemUni(id) };  // VT_LPWSTR
    var store = (IPropertyStore)link;
    store.SetValue(ref key, ref v); store.Commit();
    ((IPersistFile)link).Save(lnk, true);
    Marshal.FreeCoTaskMem(v.p);
  }
}
'@
# The icon: Windows caches a shortcut's icon by its file path, so a new icon under the same name keeps showing the
# old one on the taskbar and Start menu. The shortcuts point at a copy named after the icon's content instead
# (data\icons\newsreel-<hash>.ico): a new icon is a new path, and Windows reads it again.
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$src = Join-Path $PSScriptRoot 'newsreel.ico'
$icon = $null
if (Test-Path $src) {
  $hash = (Get-FileHash $src -Algorithm SHA256).Hash.Substring(0, 10).ToLower()
  $dir = Join-Path $root 'data\icons'; New-Item -ItemType Directory -Force $dir | Out-Null
  $icon = Join-Path $dir "newsreel-$hash.ico"
  if (-not (Test-Path $icon)) {
    Copy-Item $src $icon
    Get-ChildItem $dir -Filter 'newsreel-*.ico' | Where-Object FullName -ne $icon | Remove-Item -ErrorAction SilentlyContinue
  }
}
$shell = New-Object -ComObject WScript.Shell
$changed = $false
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  $lnk = Join-Path $dir 'Newsreel.lnk'
  if (-not (Test-Path $lnk)) { continue }
  if ((Get-ChildItem $dir -Filter 'Newsreel.lnk').Name -cne 'Newsreel.lnk') {  # as on disk; a case-only rename needs a temporary name
    $tmp = "$lnk.renaming"; [IO.File]::Move($lnk, $tmp); [IO.File]::Move($tmp, $lnk); $changed = $true
  }
  if ($icon) {
    $s = $shell.CreateShortcut($lnk)
    if ($s.IconLocation -ne "$icon,0") { $s.IconLocation = "$icon,0"; $s.Save(); $changed = $true }
  }
  [NewsreelLnk]::SetAppId($lnk, $AppId)
}
if ($changed) {
  try { & "$env:SystemRoot\System32\ie4uinit.exe" -show } catch { }  # the shell reads icons again
}
