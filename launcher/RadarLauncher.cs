using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace RadarLauncher
{
    internal static class Program
    {
        private const string MutexName = "Local\\RadarWifiLauncher";

        [STAThread]
        private static void Main()
        {
            bool ownsMutex;
            using (var mutex = new Mutex(true, MutexName, out ownsMutex))
            {
                if (!ownsMutex)
                {
                    MessageBox.Show(
                        "Radar se právě spouští. Počkejte prosím na otevření prohlížeče.",
                        "Radar",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Information);
                    return;
                }

                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new LauncherForm());
            }
        }
    }

    internal sealed class LauncherForm : Form
    {
        private const string ApiUrl = "http://127.0.0.1:8000/api/v1/health";
        private const string DevDashboardUrl = "http://127.0.0.1:5173";
        private const string BuiltDashboardUrl = "http://127.0.0.1:8000";

        private readonly Label _statusLabel;
        private readonly Label _detailLabel;
        private readonly ProgressBar _progress;
        private readonly Button _cancelButton;
        private Process _activeSetupProcess;
        private Process _backendProcess;
        private Process _frontendProcess;
        private bool _startupCompleted;

        public LauncherForm()
        {
            Text = "Radar";
            ClientSize = new Size(460, 232);
            BackColor = Color.FromArgb(17, 22, 17);
            ForeColor = Color.FromArgb(242, 247, 239);
            Font = new Font("Segoe UI", 9F, FontStyle.Regular, GraphicsUnit.Point);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            ShowInTaskbar = true;
            StartPosition = FormStartPosition.CenterScreen;

            var brand = new Label
            {
                AutoSize = true,
                ForeColor = Color.FromArgb(200, 255, 98),
                Font = new Font("Segoe UI", 10F, FontStyle.Bold, GraphicsUnit.Point),
                Location = new Point(28, 23),
                Text = "RADAR  /  SPRÁVA DOMÁCÍ SÍTĚ"
            };

            _statusLabel = new Label
            {
                AutoSize = false,
                Font = new Font("Segoe UI", 18F, FontStyle.Bold, GraphicsUnit.Point),
                Location = new Point(27, 64),
                Size = new Size(400, 38),
                Text = "Připravuji aplikaci…"
            };

            _detailLabel = new Label
            {
                AutoSize = false,
                ForeColor = Color.FromArgb(150, 161, 149),
                Location = new Point(30, 111),
                Size = new Size(395, 38),
                Text = "Kontroluji lokální služby a databázi."
            };

            _progress = new ProgressBar
            {
                Location = new Point(30, 161),
                MarqueeAnimationSpeed = 24,
                Size = new Size(294, 8),
                Style = ProgressBarStyle.Marquee
            };

            _cancelButton = new Button
            {
                BackColor = Color.FromArgb(31, 39, 31),
                FlatStyle = FlatStyle.Flat,
                ForeColor = Color.FromArgb(220, 226, 217),
                Location = new Point(340, 150),
                Size = new Size(88, 32),
                Text = "Zrušit",
                UseVisualStyleBackColor = false
            };
            _cancelButton.FlatAppearance.BorderColor = Color.FromArgb(65, 77, 64);
            _cancelButton.Click += CancelClick;

            Controls.Add(brand);
            Controls.Add(_statusLabel);
            Controls.Add(_detailLabel);
            Controls.Add(_progress);
            Controls.Add(_cancelButton);

            Shown += async delegate { await LaunchAsync(); };
            FormClosing += ClosingForm;
        }

        private async Task LaunchAsync()
        {
            string projectRoot = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar);
            string backendRoot = Path.Combine(projectRoot, "backend");
            string frontendRoot = Path.Combine(projectRoot, "frontend");
            string runtimeRoot = Path.Combine(projectRoot, ".radar-runtime");
            string python = Path.Combine(backendRoot, ".venv", "Scripts", "python.exe");
            string alembic = Path.Combine(backendRoot, ".venv", "Scripts", "alembic.exe");
            string setup = Path.Combine(projectRoot, "setup.cmd");
            string vite = Path.Combine(frontendRoot, "node_modules", "vite", "bin", "vite.js");
            // A built UI is served by the API itself on one port; Vite is only a fallback.
            bool serveBuiltUi = File.Exists(Path.Combine(frontendRoot, "dist", "index.html"));
            string dashboardUrl = serveBuiltUi ? BuiltDashboardUrl : DevDashboardUrl;

            try
            {
                Directory.CreateDirectory(runtimeRoot);

                if (!File.Exists(python) || !Directory.Exists(Path.Combine(frontendRoot, "node_modules")))
                {
                    SetStatus("První spuštění", "Instaluji Python a frontendové závislosti…");
                    var setupResult = await RunFiniteProcessAsync(
                        Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe",
                        "/d /c call \"" + setup + "\"",
                        projectRoot,
                        null,
                        TimeSpan.FromMinutes(15));
                    if (setupResult.ExitCode != 0)
                    {
                        throw new InvalidOperationException("Instalace selhala.\n" + Tail(setupResult.ErrorOrOutput, 1800));
                    }
                }

                if (!File.Exists(python) || !File.Exists(alembic) || (!serveBuiltUi && !File.Exists(vite)))
                {
                    throw new FileNotFoundException("Chybí nainstalované součásti. Spusťte setup.cmd a zkuste Radar.exe znovu.");
                }

                string processStatePath = Path.Combine(runtimeRoot, "processes.json");
                int? backendPid = ReadStoredProcessId(processStatePath, "backend_pid");
                int? frontendPid = ReadStoredProcessId(processStatePath, "frontend_pid");

                if (!IsUrlReady(ApiUrl))
                {
                    SetStatus("Připravuji databázi", "Aplikuji bezpečné lokální migrace…");
                    var migrationResult = await RunFiniteProcessAsync(
                        alembic,
                        "upgrade head",
                        backendRoot,
                        "WIFI_DATABASE_URL=sqlite+aiosqlite:///./wifi_localizer.db",
                        TimeSpan.FromMinutes(2));
                    if (migrationResult.ExitCode != 0)
                    {
                        throw new InvalidOperationException("Databázová migrace selhala.\n" + Tail(migrationResult.ErrorOrOutput, 1800));
                    }

                    SetStatus("Spouštím lokalizační API", "FastAPI se připravuje na 127.0.0.1:8000…");
                    _backendProcess = StartService(
                        python,
                        "-m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000",
                        backendRoot,
                        "WIFI_DATABASE_URL=sqlite+aiosqlite:///./wifi_localizer.db");
                    backendPid = _backendProcess.Id;

                    if (!await WaitForUrlAsync(ApiUrl, _backendProcess, TimeSpan.FromSeconds(45)))
                    {
                        throw new InvalidOperationException("Lokální API se nepřipravilo v časovém limitu.");
                    }
                }

                if (!serveBuiltUi && !IsUrlReady(dashboardUrl))
                {
                    string node = FindOnPath("node.exe");
                    if (node == null) throw new FileNotFoundException("Node.js nebyl nalezen v PATH.");

                    SetStatus("Spouštím web", "Vite připravuje uživatelské rozhraní…");
                    _frontendProcess = StartService(
                        node,
                        "\"" + vite + "\" --host 127.0.0.1 --port 5173",
                        frontendRoot,
                        null);
                    frontendPid = _frontendProcess.Id;

                    if (!await WaitForUrlAsync(dashboardUrl, _frontendProcess, TimeSpan.FromSeconds(45)))
                    {
                        throw new InvalidOperationException("Webové rozhraní se nepřipravilo v časovém limitu.");
                    }
                }

                WriteProcessState(runtimeRoot, backendPid, frontendPid);
                _startupCompleted = true;

                if (!string.Equals(Environment.GetEnvironmentVariable("RADAR_NO_BROWSER"), "1", StringComparison.Ordinal))
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = dashboardUrl,
                        UseShellExecute = true
                    });
                }

                _progress.Style = ProgressBarStyle.Continuous;
                _progress.Value = 100;
                _statusLabel.Text = "Radar je připravený";
                _detailLabel.Text = "Dashboard se otevřel v prohlížeči.";
                _cancelButton.Text = "Zavřít";
                await Task.Delay(1100);
                Close();
            }
            catch (Exception exception)
            {
                StopStartedServices();
                TerminateProcessTree(_activeSetupProcess);
                ShowFailure("Radar se nepodařilo spustit.", exception.Message);
            }
        }

        private void SetStatus(string status, string detail)
        {
            _statusLabel.Text = status;
            _detailLabel.Text = detail;
        }

        private async Task<ProcessResult> RunFiniteProcessAsync(
            string fileName,
            string arguments,
            string workingDirectory,
            string environmentEntry,
            TimeSpan timeout)
        {
            var info = new ProcessStartInfo
            {
                FileName = fileName,
                Arguments = arguments,
                WorkingDirectory = workingDirectory,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            ApplyEnvironment(info, environmentEntry);

            var process = new Process { StartInfo = info };
            _activeSetupProcess = process;
            process.Start();
            Task<string> outputTask = process.StandardOutput.ReadToEndAsync();
            Task<string> errorTask = process.StandardError.ReadToEndAsync();

            bool exited = await Task.Run(delegate { return process.WaitForExit((int)timeout.TotalMilliseconds); });
            if (!exited)
            {
                TerminateProcessTree(process);
                throw new TimeoutException("Pomocný proces překročil časový limit.");
            }

            string output = await outputTask;
            string error = await errorTask;
            int exitCode = process.ExitCode;
            process.Dispose();
            _activeSetupProcess = null;
            return new ProcessResult(exitCode, output, error);
        }

        private static Process StartService(
            string fileName,
            string arguments,
            string workingDirectory,
            string environmentEntry)
        {
            var info = new ProcessStartInfo
            {
                FileName = fileName,
                Arguments = arguments,
                WorkingDirectory = workingDirectory,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            ApplyEnvironment(info, environmentEntry);
            var process = new Process { StartInfo = info };
            process.Start();
            return process;
        }

        private static void ApplyEnvironment(ProcessStartInfo info, string environmentEntry)
        {
            if (string.IsNullOrWhiteSpace(environmentEntry)) return;
            int separator = environmentEntry.IndexOf('=');
            if (separator <= 0) return;
            info.EnvironmentVariables[environmentEntry.Substring(0, separator)] =
                environmentEntry.Substring(separator + 1);
        }

        private static async Task<bool> WaitForUrlAsync(string url, Process process, TimeSpan timeout)
        {
            return await Task.Run(delegate
            {
                DateTime deadline = DateTime.UtcNow.Add(timeout);
                while (DateTime.UtcNow < deadline)
                {
                    if (IsUrlReady(url)) return true;
                    if (process.HasExited) return false;
                    Thread.Sleep(450);
                }
                return false;
            });
        }

        private static bool IsUrlReady(string url)
        {
            try
            {
                var request = (HttpWebRequest)WebRequest.Create(url);
                request.Method = "GET";
                request.Timeout = 1000;
                request.ReadWriteTimeout = 1000;
                using (var response = (HttpWebResponse)request.GetResponse())
                {
                    return (int)response.StatusCode >= 200 && (int)response.StatusCode < 500;
                }
            }
            catch
            {
                return false;
            }
        }

        private static string FindOnPath(string executable)
        {
            string path = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
            foreach (string segment in path.Split(Path.PathSeparator))
            {
                string directory = segment.Trim().Trim('"');
                if (directory.Length == 0) continue;
                string candidate = Path.Combine(directory, executable);
                if (File.Exists(candidate)) return candidate;
            }
            return null;
        }

        private static void WriteProcessState(string runtimeRoot, int? backendPid, int? frontendPid)
        {
            string json = "{\r\n" +
                "  \"started_at\": \"" + DateTimeOffset.Now.ToString("o") + "\",\r\n" +
                "  \"backend_pid\": " + (backendPid.HasValue ? backendPid.Value.ToString() : "null") + ",\r\n" +
                "  \"frontend_pid\": " + (frontendPid.HasValue ? frontendPid.Value.ToString() : "null") + "\r\n" +
                "}\r\n";
            File.WriteAllText(Path.Combine(runtimeRoot, "processes.json"), json, new UTF8Encoding(false));
        }

        private static int? ReadStoredProcessId(string statePath, string propertyName)
        {
            if (!File.Exists(statePath)) return null;

            try
            {
                string json = File.ReadAllText(statePath, Encoding.UTF8);
                var match = Regex.Match(
                    json,
                    "\\\"" + Regex.Escape(propertyName) + "\\\"\\s*:\\s*(\\d+)",
                    RegexOptions.CultureInvariant);
                if (!match.Success) return null;

                int processId;
                if (!int.TryParse(match.Groups[1].Value, out processId)) return null;
                using (var process = Process.GetProcessById(processId))
                {
                    return process.HasExited ? (int?)null : processId;
                }
            }
            catch
            {
                return null;
            }
        }

        private void ShowFailure(string title, string details)
        {
            _progress.Style = ProgressBarStyle.Continuous;
            _progress.Value = 0;
            _statusLabel.Text = "Spuštění se nezdařilo";
            _detailLabel.Text = "Zkontrolujte instalaci a zkuste to znovu.";
            _cancelButton.Text = "Zavřít";
            MessageBox.Show(
                title + Environment.NewLine + Environment.NewLine + details,
                "Radar",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }

        private void CancelClick(object sender, EventArgs eventArgs)
        {
            if (!_startupCompleted)
            {
                TerminateProcessTree(_activeSetupProcess);
                StopStartedServices();
            }
            Close();
        }

        private void ClosingForm(object sender, FormClosingEventArgs eventArgs)
        {
            if (!_startupCompleted)
            {
                TerminateProcessTree(_activeSetupProcess);
                StopStartedServices();
            }
        }

        private void StopStartedServices()
        {
            StopProcess(_frontendProcess);
            StopProcess(_backendProcess);
        }

        private static void StopProcess(Process process)
        {
            if (process == null) return;
            try
            {
                if (!process.HasExited) process.Kill();
            }
            catch { }
        }

        private static void TerminateProcessTree(Process process)
        {
            if (process == null) return;
            try
            {
                if (process.HasExited) return;
                using (var taskKill = Process.Start(new ProcessStartInfo
                {
                    FileName = "taskkill.exe",
                    Arguments = "/PID " + process.Id + " /T /F",
                    CreateNoWindow = true,
                    UseShellExecute = false,
                    WindowStyle = ProcessWindowStyle.Hidden
                }))
                {
                    if (taskKill != null) taskKill.WaitForExit(5000);
                }
            }
            catch
            {
                try { process.Kill(); }
                catch { }
            }
        }

        private static string Tail(string value, int maxLength)
        {
            if (string.IsNullOrWhiteSpace(value)) return "Bez dalšího chybového výstupu.";
            string trimmed = value.Trim();
            return trimmed.Length <= maxLength
                ? trimmed
                : "…" + trimmed.Substring(trimmed.Length - maxLength);
        }

        private sealed class ProcessResult
        {
            public ProcessResult(int exitCode, string output, string error)
            {
                ExitCode = exitCode;
                Output = output ?? string.Empty;
                Error = error ?? string.Empty;
            }

            public int ExitCode { get; private set; }
            public string Output { get; private set; }
            public string Error { get; private set; }
            public string ErrorOrOutput
            {
                get { return string.IsNullOrWhiteSpace(Error) ? Output : Error; }
            }
        }
    }
}
