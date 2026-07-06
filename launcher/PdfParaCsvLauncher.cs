using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading;
using System.Windows.Forms;

internal static class PdfParaCsvLauncher
{
    private const int Port = 5177;
    private const string Url = "http://127.0.0.1:5177/";
    private const string StatusUrl = "http://127.0.0.1:5177/api/status";
    private const string ProjectRootFallback = @"D:\PDF CSV";

    [STAThread]
    private static int Main()
    {
        try
        {
            string root = FindProjectRoot();
            string projectDir = Path.Combine(root, "project");
            string serverFile = Path.Combine(projectDir, "dist", "server.js");

            if (!File.Exists(serverFile))
            {
                MessageBox.Show(
                    "Nao encontrei o servidor compilado em:\n\n" + serverFile + "\n\nRode o build do projeto antes de abrir.",
                    "PDF para CSV",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }

            if (!IsServerReady())
            {
                StartServer(projectDir);
                if (!WaitForServer(60000))
                {
                    MessageBox.Show(
                        "Tentei iniciar o PDF para CSV, mas o servidor nao respondeu na porta " + Port + ".",
                        "PDF para CSV",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning
                    );
                }
            }

            OpenBrowser();
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                "Nao foi possivel abrir o PDF para CSV.\n\n" + ex.Message,
                "PDF para CSV",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            return 1;
        }
    }

    private static string FindProjectRoot()
    {
        string exeRoot = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        string[] candidates = new string[]
        {
            exeRoot,
            ProjectRootFallback
        };

        foreach (string candidate in candidates)
        {
            if (File.Exists(Path.Combine(candidate, "project", "dist", "server.js")))
            {
                return candidate;
            }
        }

        return exeRoot;
    }

    private static string FindNode()
    {
        string programFiles = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        string programFilesX86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
        string[] candidates = new string[]
        {
            Path.Combine(programFiles, "nodejs", "node.exe"),
            Path.Combine(programFilesX86, "nodejs", "node.exe"),
            "node.exe"
        };

        foreach (string candidate in candidates)
        {
            if (candidate.Equals("node.exe", StringComparison.OrdinalIgnoreCase) || File.Exists(candidate))
            {
                return candidate;
            }
        }

        return "node.exe";
    }

    private static void StartServer(string projectDir)
    {
        ProcessStartInfo info = new ProcessStartInfo();
        info.FileName = FindNode();
        info.Arguments = "dist/server.js";
        info.WorkingDirectory = projectDir;
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WindowStyle = ProcessWindowStyle.Hidden;
        info.EnvironmentVariables["PORT"] = Port.ToString();
        Process.Start(info);
    }

    private static bool WaitForServer(int timeoutMs)
    {
        Stopwatch watch = Stopwatch.StartNew();
        while (watch.ElapsedMilliseconds < timeoutMs)
        {
            if (IsServerReady())
            {
                return true;
            }
            Thread.Sleep(500);
        }
        return false;
    }

    private static bool IsServerReady()
    {
        try
        {
            HttpWebRequest request = (HttpWebRequest)WebRequest.Create(StatusUrl);
            request.Method = "GET";
            request.Timeout = 1200;
            request.ReadWriteTimeout = 1200;
            using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
            {
                return response.StatusCode == HttpStatusCode.OK;
            }
        }
        catch
        {
            return false;
        }
    }

    private static void OpenBrowser()
    {
        ProcessStartInfo info = new ProcessStartInfo();
        info.FileName = "cmd.exe";
        info.Arguments = "/c start \"\" \"" + Url + "\"";
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WindowStyle = ProcessWindowStyle.Hidden;
        Process.Start(info);
    }
}
