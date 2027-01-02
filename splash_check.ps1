param([string]$Exe = 'C:\00 SOURCE\xenoforo-thread-archiver.exe')
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;using System.Text;using System.Runtime.InteropServices;using System.Collections.Generic;
public class W3 {
 public class WinInfo { public IntPtr H; public uint Pid; public string Title; public int L,T,R,B; }
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
 public delegate bool EnumProc(IntPtr h, IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int n);
 [DllImport("user32.dll")] static extern int GetWindowTextLength(IntPtr h);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
 [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
 [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int n);
 [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
 static string Txt(IntPtr h){int n=GetWindowTextLength(h);var sb=new StringBuilder(n+2);GetWindowText(h,sb,sb.Capacity);return sb.ToString();}
 public static List<WinInfo> All(uint want){var l=new List<WinInfo>();
  EnumWindows((h,p)=>{uint pid;GetWindowThreadProcessId(h,out pid);if(pid==want && IsWindowVisible(h)){RECT r;GetWindowRect(h,out r);var wi=new WinInfo();wi.H=h;wi.Pid=pid;wi.Title=Txt(h);wi.L=r.L;wi.T=r.T;wi.R=r.R;wi.B=r.B;l.Add(wi);}return true;},IntPtr.Zero);return l;}
 public static bool Print(IntPtr h, IntPtr hdc, uint flags){ return PrintWindow(h,hdc,flags); }
 public static int ExStyle(IntPtr h){ return GetWindowLong(h, -20); }
}
"@
$p = Start-Process $Exe -PassThru
$sw = [Diagnostics.Stopwatch]::StartNew()
$splashShot = $false
$splashTime = -1
while (-not $splashShot -and $sw.Elapsed.TotalSeconds -lt 30) {
    $wins = [W3]::All([uint32]$p.Id)
    $w = $wins | Where-Object { ($_.R - $_.L) -gt 400 } | Select-Object -First 1
    if ($w) {
        $splashTime = $sw.Elapsed.TotalSeconds
        $bw = $w.R - $w.L; $bh = $w.B - $w.T
        $bmp = New-Object System.Drawing.Bitmap($bw, $bh)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $dc = $g.GetHdc()
        [W3]::Print($w.H, $dc, 2) | Out-Null
        $g.ReleaseHdc($dc)
        if ($env:SPLASH_SHOT) { $shotPath = $env:SPLASH_SHOT } else { $shotPath = 'C:\Users\Carlo\AppData\Local\Temp\opencode\splash_shot.png' }
        $bmp.Save($shotPath, [System.Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose()
        "SPLASH after {0:N2}s title='{1}' size={2}x{3} topmost={4}" -f $splashTime, $w.Title, $bw, $bh, (([W3]::ExStyle($w.H) -band 0x8) -ne 0)
        $splashShot = $true
    }
    Start-Sleep -Milliseconds 100
}

$hit = $null
$deadline = 40
while ($sw.Elapsed.TotalSeconds -lt $deadline) {
    $hit = Get-Process | Where-Object { $_.ProcessName -match '^xenoforo-thread-(archiver|sequential-downloader|manager)' -and $_.MainWindowTitle -match 'Xen[Ff]oro Thread (Archiver|Sequential Downloader|Manager)' } | Select-Object -First 1
    if ($hit) { break }
    Start-Sleep -Milliseconds 200
}
$sw.Stop()
if ($hit) { "MAIN after {0:N2}s title='{1}' pid={2}" -f $sw.Elapsed.TotalSeconds, $hit.MainWindowTitle, $hit.Id }
else { "NO MAIN WINDOW" }
Get-Process | Where-Object { $_.ProcessName -match 'trimmed|xenoforo-thread' } | Stop-Process -Force -ErrorAction SilentlyContinue
