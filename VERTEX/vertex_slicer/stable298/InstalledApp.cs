using System;
using System.IO;
using Microsoft.Win32;

static class InstalledApp
{
    internal const string Version = "2.9.8.6";
    internal const string RegistryPath = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\VERTEX SLICER";

    internal static void Register(string destination, long installedBytes, string registryPath = RegistryPath)
    {
        string launcher = Path.Combine(destination, "VERTEX-SLICER.exe");
        string uninstaller = Path.Combine(destination, "Uninstall-VERTEX-SLICER.exe");
        if (!File.Exists(launcher) || !File.Exists(uninstaller))
            throw new IOException("La instalación no incluye los archivos necesarios.");
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(registryPath))
        {
            key.SetValue("DisplayName", "VERTEX SLICER");
            key.SetValue("DisplayVersion", Version);
            key.SetValue("Publisher", "VERTEX 3D PRINTERS");
            key.SetValue("InstallLocation", destination);
            key.SetValue("DisplayIcon", Quote(launcher) + ",0");
            key.SetValue("UninstallString", Quote(uninstaller));
            key.SetValue("EstimatedSize", (int)Math.Min(int.MaxValue, (installedBytes + 1023) / 1024), RegistryValueKind.DWord);
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
    }

    private static string Quote(string path) { return "\"" + path + "\""; }

    internal static string Root()
    {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "VERTEX SLICER");
    }
}
