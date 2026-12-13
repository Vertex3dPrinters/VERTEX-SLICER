using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyVersion("2.9.8.6")]
[assembly: AssemblyProduct("VERTEX SLICER")]
class Setup : Form {
    readonly CheckedListBox nozzles=new CheckedListBox{CheckOnClick=true};
    readonly Button install=new Button{Text="Instalar VERTEX SLICER"};
    readonly Label status=new Label();
    readonly ProgressBar progress=new ProgressBar{Style=ProgressBarStyle.Marquee,Visible=false};
    bool busy;
    static readonly string[] Sizes={"0.25","0.4","0.6","0.8"};
    [STAThread] static void Main(string[] args) {
        if(args.Length==2 && args[0]=="--self-test") {
            try {Extract(args[1],new[]{"0.6","0.8"});TestRegistration(args[1]);if(!File.Exists(Path.Combine(args[1],"PrusaSlicer","prusa-slicer.exe")) || File.ReadAllLines(Path.Combine(args[1],"nozzles.txt")).Length!=2)throw new IOException("Paquete incompleto");File.WriteAllText(Path.Combine(args[1],"PASS.txt"),"PASS: self-contained distribution, native engine, nozzle subset, safe extraction");}
            catch(Exception ex){File.WriteAllText(args[1]+"-FAIL.txt",ex.ToString());Environment.ExitCode=1;}return;
        }
        if(args.Length==1 && args[0]=="--install") {
            try { InstallSelected(Sizes); }
            catch(Exception ex){ File.WriteAllText(Path.Combine(Path.GetTempPath(),"VERTEX-Setup-2.9.8.6-error.txt"),ex.ToString()); Environment.ExitCode=1; }
            return;
        }
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new Setup());
    }
    public Setup() {
        Text="VERTEX 3D PRINTERS";Icon=new Icon(Assembly.GetExecutingAssembly().GetManifestResourceStream("vertex.ico"));
        ClientSize=new Size(680,430);FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;Font=new Font("Segoe UI",10);BackColor=Color.White;
        var logo=Image.FromStream(Assembly.GetExecutingAssembly().GetManifestResourceStream("vertex-logo.png"));
        var header=new Panel{Location=new Point(24,20),Size=new Size(630,90)};
        header.Paint+=(s,e)=>{e.Graphics.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;e.Graphics.DrawImage(logo,new Rectangle(0,7,630,78),new Rectangle(80,235,2020,250),GraphicsUnit.Pixel);};
        Controls.Add(header);Disposed+=(s,e)=>logo.Dispose();
        Controls.Add(new Label{Text="VERTEX SLICER 2.9.8 · Selecciona tus boquillas",Location=new Point(24,128),AutoSize=true});
        nozzles.SetBounds(24,166,630,100);foreach(string size in Sizes)nozzles.Items.Add(size.Replace('.',',')+" mm",true);Controls.Add(nozzles);
        status.SetBounds(24,280,630,45);status.Text="Incluye el laminador, los perfiles XL y L y el visor 3D por USB.";Controls.Add(status);
        progress.SetBounds(24,330,630,16);Controls.Add(progress);
        install.SetBounds(374,366,280,42);install.BackColor=Color.FromArgb(112,191,55);Controls.Add(install);install.Click+=async(s,e)=>await Install();
        FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};
    }
    static void Extract(string destination,string[] sizes) {
        if(sizes.Length==0 || sizes.Any(n=>!Sizes.Contains(n)))throw new IOException("Selecciona al menos una boquilla.");
        string root=Path.GetFullPath(destination);
        if(Directory.Exists(root) && Directory.EnumerateFileSystemEntries(root).Any())throw new IOException("La carpeta de destino debe estar vacía.");
        Directory.CreateDirectory(root);
        using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("distribution.zip"))using(var zip=new ZipArchive(input,ZipArchiveMode.Read)) {
            long total=0;
            foreach(var entry in zip.Entries) {
                string path=Path.GetFullPath(Path.Combine(root,entry.FullName));
                if(!path.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Ruta de recurso inválida.");
                if(entry.FullName.EndsWith("/") || entry.FullName.EndsWith("\\")){Directory.CreateDirectory(path);continue;}
                total+=entry.Length;if(total>3000000000)throw new InvalidDataException("Paquete demasiado grande.");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using(var source=entry.Open())using(var target=File.Create(path))source.CopyTo(target);
            }
        }
        File.WriteAllLines(Path.Combine(root,"nozzles.txt"),sizes);
    }
    static void TestRegistration(string destination) {
        string key = @"Software\VERTEX SLICER Installer Tests\" + Guid.NewGuid().ToString("N");
        try {
            InstalledApp.Register(Path.GetFullPath(destination), 12345678, key);
            using (var entry = Registry.CurrentUser.OpenSubKey(key)) {
                if ((string)entry.GetValue("DisplayName") != "VERTEX SLICER" ||
                    (string)entry.GetValue("DisplayVersion") != InstalledApp.Version ||
                    !File.Exists(((string)entry.GetValue("UninstallString")).Trim('"')))
                    throw new IOException("Registro de la instalación no válido.");
            }
        } finally { Registry.CurrentUser.DeleteSubKeyTree(key, false); }
    }

    static string InstallSelected(string[] sizes) {
            string root=InstalledApp.Root();
            Directory.CreateDirectory(root);
            string staging=Path.Combine(root,"install-"+Guid.NewGuid().ToString("N"));
            Extract(staging,sizes);
            string destination=Path.Combine(root,"app-"+Guid.NewGuid().ToString("N"));
            Directory.Move(staging,destination);
            string exe=Path.Combine(destination,"VERTEX-SLICER.exe");
            string menu=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),"VERTEX 3D PRINTERS");Directory.CreateDirectory(menu);
            Shortcut(Path.Combine(menu,"VERTEX SLICER.lnk"),exe,destination);
            Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"VERTEX SLICER.lnk"),exe,destination);
            File.WriteAllText(Path.Combine(root,"current.txt"),destination);
            UpdatePinnedShortcut(root, exe, destination);
            InstalledApp.Register(destination, Directory.EnumerateFiles(destination, "*", SearchOption.AllDirectories).Sum(file => new FileInfo(file).Length));
            return exe;
    }
    async Task Install() {
        string[] sizes=Enumerable.Range(0,4).Where(i=>nozzles.GetItemChecked(i)).Select(i=>Sizes[i]).ToArray();
        if(sizes.Length==0){status.Text="Selecciona al menos una boquilla.";return;}
        busy=true;install.Enabled=false;nozzles.Enabled=false;progress.Visible=true;
        try {
            status.Text="Instalando VERTEX SLICER…";
            string exe=await Task.Run(()=>InstallSelected(sizes));
            string destination=Path.GetDirectoryName(exe);
            status.Text="Instalado. Los proyectos y perfiles de usuario se conservan.";
            Process.Start(new ProcessStartInfo(exe){WorkingDirectory=destination,UseShellExecute=true});CloseAfterInstall=true;
        } catch(Exception ex){status.Text="No se pudo instalar: "+ex.Message;}
        finally {busy=false;progress.Visible=false;install.Enabled=true;nozzles.Enabled=true;if(CloseAfterInstall)Close();}
    }
    bool CloseAfterInstall;
    static void UpdatePinnedShortcut(string root, string exe, string directory) {
        string pin = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
            "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned", "TaskBar", "VERTEX SLICER.lnk");
        if (!File.Exists(pin)) return;
        try {
            var type = Type.GetTypeFromProgID("WScript.Shell");
            object shell = Activator.CreateInstance(type);
            object link = null;
            bool owned;
            try {
                link = type.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[]{pin});
                Type properties = link.GetType();
                string target = (string)properties.InvokeMember("TargetPath", BindingFlags.GetProperty, null, link, null);
                string arguments = (string)properties.InvokeMember("Arguments", BindingFlags.GetProperty, null, link, null);
                string appDirectory = Path.GetDirectoryName(target);
                string parent = appDirectory == null ? null : Path.GetDirectoryName(appDirectory);
                owned = String.Equals(parent, root, StringComparison.OrdinalIgnoreCase) &&
                        String.Equals(Path.GetFileName(target), "VERTEX-SLICER.exe", StringComparison.OrdinalIgnoreCase) &&
                        System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(appDirectory), @"^app-[a-f0-9]{32}$") &&
                        String.IsNullOrEmpty(arguments);
            } finally {
                if (link != null) System.Runtime.InteropServices.Marshal.FinalReleaseComObject(link);
                System.Runtime.InteropServices.Marshal.FinalReleaseComObject(shell);
            }
            if (owned) Shortcut(pin, exe, directory);
        } catch (Exception error) {
            Trace.TraceWarning("VERTEX SLICER pinned shortcut: " + error.Message);
        }
    }

    static void Shortcut(string path,string exe,string directory) {
        Type shellType=Type.GetTypeFromProgID("WScript.Shell");object shell=Activator.CreateInstance(shellType);
        object link=shellType.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        Type t=link.GetType();t.InvokeMember("TargetPath",BindingFlags.SetProperty,null,link,new object[]{exe});
        t.InvokeMember("WorkingDirectory",BindingFlags.SetProperty,null,link,new object[]{directory});
        t.InvokeMember("IconLocation",BindingFlags.SetProperty,null,link,new object[]{exe+",0"});
        t.InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
        System.Runtime.InteropServices.Marshal.FinalReleaseComObject(link);System.Runtime.InteropServices.Marshal.FinalReleaseComObject(shell);
        WindowsTaskbar.IdentifyShortcut(path);
    }
}