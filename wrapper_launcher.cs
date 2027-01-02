using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

class SplashForm : Form
{
    public SplashForm(Image img)
    {
        Text = "tk";
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        ShowInTaskbar = false;
        ClientSize = img.Size;
        BackColor = Color.Black;
        PictureBox pb = new PictureBox();
        pb.Image = img;
        pb.Dock = DockStyle.Fill;
        pb.SizeMode = PictureBoxSizeMode.StretchImage;
        Controls.Add(pb);
    }
}

class Program
{
    const string Product = "__PRODUCT__";
    const string Tag = "__TAG__";
    const string InnerExe = "__INNER_EXE__";
    const string DisplayName = "__DISPLAY_NAME__";

    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        Image splashImg = null;
        try
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("splash.png"))
            {
                if (s != null)
                {
                    using (Image tmp = Image.FromStream(s))
                    {
                        splashImg = new Bitmap(tmp);
                    }
                }
            }
        }
        catch { }

        SplashForm splash = splashImg != null ? new SplashForm(splashImg) : null;
        if (splash != null)
        {
            splash.Show();
            Application.DoEvents();
        }

        try
        {
            string baseDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "XenforoThreadArchiver", Product);
            string cacheDir = Path.Combine(baseDir, "app");
            string innerPath = Path.Combine(cacheDir, InnerExe);
            if (!File.Exists(innerPath) || !CacheIsCurrent(cacheDir))
            {
                ExtractPayload(cacheDir, innerPath);
            }

            ProcessStartInfo psi = new ProcessStartInfo(innerPath);
            psi.UseShellExecute = false;
            psi.WorkingDirectory = cacheDir;
            Process proc = Process.Start(psi);

            if (splash != null)
            {
                System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
                timer.Interval = 150;
                DateTime deadline = DateTime.UtcNow.AddSeconds(30);
                timer.Tick += delegate
                {
                    bool close = false;
                    try
                    {
                        if (proc == null || proc.HasExited || proc.MainWindowHandle != IntPtr.Zero)
                            close = true;
                    }
                    catch { close = true; }
                    if (DateTime.UtcNow > deadline) close = true;
                    if (close)
                    {
                        timer.Stop();
                        splash.Close();
                    }
                };
                timer.Start();
                Application.Run(splash);
            }
            return 0;
        }
        catch (Exception ex)
        {
            if (splash != null) splash.Close();
            MessageBox.Show("Could not start " + DisplayName + ":\n" + ex.Message,
                DisplayName, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static bool CacheIsCurrent(string cacheDir)
    {
        try
        {
            string marker = Path.Combine(cacheDir, "payload.tag");
            return File.Exists(marker) && File.ReadAllText(marker).Trim() == Tag;
        }
        catch { return false; }
    }

    static void ExtractPayload(string cacheDir, string innerPath)
    {
        string root = Path.GetDirectoryName(cacheDir);
        Directory.CreateDirectory(root);
        string mutexName = "Local\\XenforoThreadWrapper_" + Product;
        using (Mutex mutex = new Mutex(false, mutexName))
        {
            bool owned = false;
            try
            {
                try { owned = mutex.WaitOne(TimeSpan.FromSeconds(120)); }
                catch (AbandonedMutexException) { owned = true; }
                if (File.Exists(innerPath) && CacheIsCurrent(cacheDir)) return;
                if (Directory.Exists(cacheDir))
                {
                    try { Directory.Delete(cacheDir, true); }
                    catch (Exception ex)
                    {
                        throw new Exception("Could not replace the cached app. Close any running copy and try again.", ex);
                    }
                }

                string tmpZip = cacheDir + ".payload-" + Process.GetCurrentProcess().Id + ".zip";
                string tmpExtract = cacheDir + ".tmp-" + Process.GetCurrentProcess().Id;
                if (File.Exists(tmpZip)) File.Delete(tmpZip);
                if (Directory.Exists(tmpExtract)) Directory.Delete(tmpExtract, true);

                using (Stream rs = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
                {
                    if (rs == null) throw new Exception("Missing embedded payload.");
                    using (FileStream fs = new FileStream(tmpZip, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        rs.CopyTo(fs);
                    }
                }

                Directory.CreateDirectory(Path.GetDirectoryName(tmpExtract));
                ZipFile.ExtractToDirectory(tmpZip, tmpExtract);
                File.Delete(tmpZip);

                try
                {
                    Directory.Move(tmpExtract, cacheDir);
                    File.WriteAllText(Path.Combine(cacheDir, "payload.tag"), Tag);
                }
                catch
                {
                    try { Directory.Delete(tmpExtract, true); } catch { }
                    throw;
                }
            }
            finally
            {
                if (owned)
                {
                    try { mutex.ReleaseMutex(); } catch { }
                }
            }
        }
    }
}
