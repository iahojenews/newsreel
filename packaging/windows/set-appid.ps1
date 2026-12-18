# Writes newsreel's AppUserModelID into its shortcuts (Start menu and Desktop). The app declares the same ID
# (desktop.APP_ID); with it on the shortcut, the taskbar button takes the shortcut's icon and pinning pins newsreel,
# not pythonw.exe. Safe to run again: a shortcut that already has the ID is left as it is.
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
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  $lnk = Join-Path $dir 'newsreel.lnk'
  if (Test-Path $lnk) { [NewsreelLnk]::SetAppId($lnk, $AppId) }
}
