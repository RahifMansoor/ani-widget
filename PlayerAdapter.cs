using System;
using System.Diagnostics;
using System.IO;
using System.Text;

class PlayerAdapter {
    static string Quote(string value) {
        var text = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in value) {
            if (c == '\\') { slashes++; continue; }
            if (c == '"') { text.Append('\\', slashes * 2 + 1); text.Append(c); }
            else { text.Append('\\', slashes); text.Append(c); }
            slashes = 0;
        }
        text.Append('\\', slashes * 2); text.Append('"');
        return text.ToString();
    }
    static int Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Environment.GetEnvironmentVariable("ANI_WIDGET_PYTHON");
        if (String.IsNullOrEmpty(python)) { Console.Error.WriteLine("Missing widget Python path."); return 1; }
        var command = new StringBuilder(Quote(Path.Combine(root, "rs_player.py")));
        foreach (string arg in args) { command.Append(' '); command.Append(Quote(arg)); }
        var info = new ProcessStartInfo(python, command.ToString());
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        using (var process = Process.Start(info)) { process.WaitForExit(); return process.ExitCode; }
    }
}
