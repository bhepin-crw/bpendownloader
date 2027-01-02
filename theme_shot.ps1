param([Parameter(Mandatory=$true)][string]$Exe, [string]$Shot = '')
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;using System.Text;using System.Runtime.InteropServices;using System.Collections.Generic;
public class WM2 {
 public class WinInfo { public IntPtr H; public uint Pid; public string Title; public int L,T,R,B; }
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
 public delegate bool EnumProc(IntPtr h, IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern int GetWindowTextLength(IntPtr h);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
 static string Txt(IntPtr h){int n=GetWindowTextLength(h);var sb=new StringBuilder(n+2);GetWindowText(h,sb,sb.Capacity);return sb.ToString();}
 public static List<WinInfo> All(){var l=new List<WinInfo>();
  EnumWindows((h,p)=>{uint pid;GetWindowThreadProcessId(h,out pid);if(IsWindowVisible(h)){RECT r;GetWindowRect(h,out r);string t=Txt(h);if(t.Length>0){var wi=new WinInfo();wi.H=h;wi.Pid=pid;wi.Title=t;wi.L=r.L;wi.T=r.T;wi.R=r.R;wi.B=r.B;l.Add(wi);}}return true;},IntPtr.Zero);return l;}
 public static bool Print(IntPtr h, IntPtr hdc, uint flags){ return PrintWindow(h,hdc,flags); }
 public static void Foreground(IntPtr h){ ShowWindow(h,9); SetForegroundWindow(h); }
}
"@
$p = Start-Process $Exe -PassThru
$sw = [Diagnostics.Stopwatch]::StartNew()
$found = $null
$exeName = [System.IO.Path]::GetFileNameWithoutExtension($Exe)
while ($sw.Elapsed.TotalSeconds -lt 120) {
    $hit = [WM2]::All() | Where-Object {
        $_.Title -cmatch "Xen[Ff]oro Thread (Archiver|Sequential Downloader|Manager)" -and
        ((Get-Process -Id $_.Pid -ErrorAction SilentlyContinue).ProcessName -match '^xenoforo-thread-(archiver|sequential-downloader|manager)')
    } | Select-Object -First 1
    if ($hit) { $found = $hit; break }
    Start-Sleep -Milliseconds 200
}
$sw.Stop()
if (-not $found) {
    "NO WINDOW after {0:N1}s" -f $sw.Elapsed.TotalSeconds
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    exit 1
}
"VISIBLE WINDOW after {0:N1}s : pid={1} title='{2}' size={3}x{4}" -f $sw.Elapsed.TotalSeconds, $found.Pid, $found.Title, ($found.R - $found.L), ($found.B - $found.T)
Start-Sleep -Milliseconds 1200
$w = $found.R - $found.L; $h = $found.B - $found.T
$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()
$ok = [WM2]::Print($found.H, $hdc, 2)
$g.ReleaseHdc($hdc)
if (-not $ok) {
    [WM2]::Foreground($found.H)
    Start-Sleep -Milliseconds 700
    $g.CopyFromScreen($found.L, $found.T, 0, 0, (New-Object System.Drawing.Size $w, $h))
    "used screen capture fallback"
}
foreach ($pt in @(@{n='titlebar'; x=[int]($w*0.5); y=14}, @{n='body'; x=[int]($w*0.5); y=60})) {
    $c = $bmp.GetPixel($pt.x, $pt.y)
    "PIXEL {0,-9} rgb({1},{2},{3})" -f $pt.n, $c.R, $c.G, $c.B
}
if ($Shot) { $bmp.Save($Shot, [System.Drawing.Imaging.ImageFormat]::Png); "SHOT $Shot" }
$g.Dispose(); $bmp.Dispose()
Get-Process -Name $exeName -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
"stopped"
