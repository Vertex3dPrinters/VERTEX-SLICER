using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

static class Uninstall
{
    [STAThread]
    static void Main(string[] args)
    {
        try
        {
            if (args.Length == 1 && args[0].StartsWith("--after=", StringComparison.Ordinal))
            {
                Finish(int.Parse(args[0].Substring(8)));
                return;
            }
            if (args.Length != 0)
                throw new InvalidOperationException("Parámetros de desinstalación incorrectos.");
            if (!String.Equals(Application.ExecutablePath, ActiveUninstaller(), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Abre la desinstalación desde Aplicaciones instaladas.");
            EnsureClosed();
            if (MessageBox.Show("¿Desinstalar VERTEX SLICER? Se conservarán tus perfiles y calibraciones.",
                "VERTEX SLICER", MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes)
                return;
            string temp = Path.Combine(Path.GetTempPath(), "VERTEX-Uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
            File.Copy(Application.ExecutablePath, temp);
            using (Process parent = Process.GetCurrentProcess())
                Process.Start(new ProcessStartInfo(temp, "--after=" + parent.Id) { UseShellExecute = false });
        }
        catch (Exception ex)
        {
            MessageBox.Show(ex.Message, "VERTEX SLICER", MessageBoxButtons.OK, MessageBoxIcon.Error);
            Environment.ExitCode = 1;
        }
    }

    static string ActiveUninstaller()
    {
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(InstalledApp.RegistryPath))
        {
            string path = key == null ? "" : (string)key.GetValue("InstallLocation", "");
            if (String.IsNullOrEmpty(path) || !IsAppDirectory(new DirectoryInfo(path)))
                throw new IOException("No se encuentra una instalación registrada de VERTEX SLICER.");
            return Path.Combine(path, "Uninstall-VERTEX-SLICER.exe");
        }
    }

    static void Finish(int parentId)
    {
        if (!Regex.IsMatch(Path.GetFileName(Application.ExecutablePath), @"^VERTEX-Uninstall-[a-f0-9]{32}\.exe$"))
            throw new IOException("Ruta del desinstalador temporal no válida.");
        try
        {
            using (Process parent = Process.GetProcessById(parentId))
            {
                if (!String.Equals(parent.MainModule.FileName, ActiveUninstaller(), StringComparison.OrdinalIgnoreCase) ||
                    !parent.WaitForExit(10000))
                    throw new IOException("No se pudo cerrar el desinstalador.");
            }
        }
        catch (ArgumentException) { }
        ActiveUninstaller();
        EnsureClosed();
        var root = new DirectoryInfo(InstalledApp.Root());
        if ((root.Attributes & FileAttributes.ReparsePoint) != 0)
            throw new IOException("La carpeta de VERTEX es un enlace. Revisa la instalación.");
        foreach (var directory in root.GetDirectories("app-*").Where(IsAppDirectory))
        {
            if (ContainsLink(directory))
                throw new IOException("La carpeta de VERTEX contiene un enlace. Revisa la instalación.");
            directory.Delete(true);
        }
        File.Delete(Path.Combine(root.FullName, "current.txt"));
        RemoveShortcut(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory));
        RemoveShortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "VERTEX 3D PRINTERS"));
        Registry.CurrentUser.DeleteSubKeyTree(InstalledApp.RegistryPath, false);
        MessageBox.Show("VERTEX SLICER se ha desinstalado.", "VERTEX SLICER");
    }

    static bool IsAppDirectory(DirectoryInfo directory)
    {
        return directory.Exists && directory.Parent != null &&
            String.Equals(directory.Parent.FullName, InstalledApp.Root(), StringComparison.OrdinalIgnoreCase) &&
            Regex.IsMatch(directory.Name, @"^app-[a-f0-9]{32}$") &&
            (directory.Attributes & FileAttributes.ReparsePoint) == 0 &&
            File.Exists(Path.Combine(directory.FullName, "distribution.json")) &&
            File.Exists(Path.Combine(directory.FullName, "VERTEX-SLICER.exe")) &&
            File.Exists(Path.Combine(directory.FullName, "PrusaSlicer", "prusa-slicer.exe"));
    }

    static bool ContainsLink(DirectoryInfo directory)
    {
        foreach (FileSystemInfo item in directory.EnumerateFileSystemInfos())
        {
            if ((item.Attributes & FileAttributes.ReparsePoint) != 0)
                return true;
            if (item is DirectoryInfo && ContainsLink((DirectoryInfo)item))
                return true;
        }
        return false;
    }

    static void EnsureClosed()
    {
        string root = InstalledApp.Root() + Path.DirectorySeparatorChar;
        foreach (string name in new[] { "VERTEX-SLICER", "prusa-slicer", "prusa-gcodeviewer", "prusa-slicer-console" })
            foreach (Process proc in Process.GetProcessesByName(name))
                using (proc)
                    if (proc.MainModule.FileName.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                        throw new IOException("Cierra VERTEX SLICER antes de desinstalarlo.");
    }

    static void RemoveShortcut(string directory)
    {
        string path = Path.Combine(directory, "VERTEX SLICER.lnk");
        if (!File.Exists(path)) return;
        Type type = Type.GetTypeFromProgID("WScript.Shell");
        object shell = Activator.CreateInstance(type);
        object link = null;
        try
        {
            link = type.InvokeMember("CreateShortcut", System.Reflection.BindingFlags.InvokeMethod, null, shell, new object[] { path });
            string target = (string)link.GetType().InvokeMember("TargetPath", System.Reflection.BindingFlags.GetProperty, null, link, null);
            if (target.StartsWith(InstalledApp.Root() + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                File.Delete(path);
        }
        finally
        {
            if (link != null) System.Runtime.InteropServices.Marshal.FinalReleaseComObject(link);
            System.Runtime.InteropServices.Marshal.FinalReleaseComObject(shell);
        }
    }
}
