param([Parameter(Mandatory=$true)][string]$Exe)
Add-Type -TypeDefinition @"
using System;using System.Text;using System.Runtime.InteropServices;using System.Collections.Generic;
public class WM {
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
 public delegate bool EnumProc(IntPtr h, IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern int GetWindowTextLength(IntPtr h);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
 static string Txt(IntPtr h){int n=GetWindowTextLength(h);var sb=new StringBuilder(n+2);GetWindowText(h,sb,sb.Capacity);return sb.ToString();}
 public static List<string> All(){var l=new List<string>();
  EnumWindows((h,p)=>{uint pid;GetWindowThreadProcessId(h,out pid);if(IsWindowVisible(h)){RECT r;GetWindowRect(h,out r);string t=Txt(h);if(t.Length>0)l.Add(pid+"::"+t+" "+(r.R-r.L)+"x"+(r.B-r.T));}return true;},IntPtr.Zero);return l;}
}
"@
$before = (Get-Date)
$p = Start-Process $Exe -PassThru
$sw = [Diagnostics.Stopwatch]::StartNew()
$found = $null
while ($sw.Elapsed.TotalSeconds -lt 120) {
    $wins = [WM]::All()
    $hit = $wins | Where-Object { $_ -cmatch "::Xen[Ff]oro Thread (Archiver|Sequential Downloader|Manager)( v\.1\.0)? \d+x\d+$" }
    if ($hit) { $found = $hit; break }
    Start-Sleep -Milliseconds 200
}
$sw.Stop()
if ($found) {
    "VISIBLE WINDOW after {0:N1}s : {1}" -f $sw.Elapsed.TotalSeconds, $found
} else {
    "NO WINDOW after {0:N1}s" -f $sw.Elapsed.TotalSeconds
    [WM]::All() | Where-Object { $_ -match "Error|Unhandled|xfprobe|xenoforo" } | ForEach-Object { "  win: $_" }
}
