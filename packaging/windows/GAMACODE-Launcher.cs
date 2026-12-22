using System;
using System.Diagnostics;
using System.IO;
using System.Threading;

class Program {
    static string FindExe(params string[] rel) {
        foreach (var r in rel) {
            string[] roots = new string[] {
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)
            };
            foreach (var root in roots) {
                if (string.IsNullOrEmpty(root)) continue;
                string p = Path.Combine(root, r);
                if (File.Exists(p)) return p;
            }
        }
        return null;
    }
    static bool Healthy(string url) {
        try {
            var req = (System.Net.HttpWebRequest)System.Net.WebRequest.Create(url);
            req.Timeout = 700;
            using (var r = req.GetResponse()) { return true; }
        } catch { return false; }
    }
    [STAThread]
    static void Main() {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        int port = 7125;
        try {
            foreach (var line in File.ReadAllLines(Path.Combine(dir, "config.env"))) {
                var s = line.Trim();
                if (s.StartsWith("HARNESS_PORT=")) { int.TryParse(s.Substring(13).Trim(), out port); break; }
            }
        } catch {}
        string baseUrl = "http://127.0.0.1:" + port;
        if (!Healthy(baseUrl + "/health")) {
            try {
                var psi = new ProcessStartInfo(Path.Combine(dir, "gamacode.exe"));
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                psi.WorkingDirectory = string.IsNullOrEmpty(home) ? dir : home;
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                Process.Start(psi);
            } catch {}
            for (int i = 0; i < 50; i++) {
                if (Healthy(baseUrl + "/health")) break;
                Thread.Sleep(300);
            }
        }
        string url = baseUrl + "/ui";
        string browser = FindExe(@"Google\Chrome\Application\chrome.exe", @"Microsoft\Edge\Application\msedge.exe", @"Chromium\Application\chrome.exe");
        if (browser != null) {
            try {
                var psi2 = new ProcessStartInfo(browser, "--app=" + url);
                psi2.UseShellExecute = false;
                Process.Start(psi2);
                return;
            } catch {}
        }
        try { Process.Start(url); } catch {}
    }
}
