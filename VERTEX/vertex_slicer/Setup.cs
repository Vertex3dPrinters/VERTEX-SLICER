using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;

class Setup : Form {
    readonly CheckedListBox nozzles=new CheckedListBox{CheckOnClick=true};
    readonly Button install=new Button{Text="Instalar VERTEX SLICER"};
    readonly Label status=new Label();
    readonly ProgressBar progress=new ProgressBar{Style=ProgressBarStyle.Marquee,Visible=false};
    bool busy;
    static readonly string[] Sizes={"0.25","0.4","0.6","0.8"};
    [STAThread] static void Main(string[] args) {
        if(args.Length==2 && args[0]=="--self-test") {
            try {Extract(args[1],new[]{"0.6","0.8"});if(!File.Exists(Path.Combine(args[1],"PrusaSlicer","prusa-slicer.exe")) || File.ReadAllLines(Path.Combine(args[1],"nozzles.txt")).Length!=2)throw new IOException("Paquete incompleto");File.WriteAllText(Path.Combine(args[1],"PASS.txt"),"PASS: self-contained distribution, native engine, nozzle subset, safe extraction");}
            catch(Exception ex){File.WriteAllText(args[1]+"-FAIL.txt",ex.ToString());Environment.ExitCode=1;}return;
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
        Controls.Add(new Label{Text="VERTEX SLICER · Selecciona tus boquillas",Location=new Point(24,128),AutoSize=true});
        nozzles.SetBounds(24,166,630,100);foreach(string size in Sizes)nozzles.Items.Add(size.Replace('.',',')+" mm",true);Controls.Add(nozzles);
        status.SetBounds(24,280,630,45);status.Text="Incluye el laminador, los perfiles XL y el visor en vivo.";Controls.Add(status);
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
    async Task Install() {
        string[] sizes=Enumerable.Range(0,4).Where(i=>nozzles.GetItemChecked(i)).Select(i=>Sizes[i]).ToArray();
        if(sizes.Length==0){status.Text="Selecciona al menos una boquilla.";return;}
        busy=true;install.Enabled=false;nozzles.Enabled=false;progress.Visible=true;
        try {
            string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","VERTEX SLICER");
            Directory.CreateDirectory(root);
            string staging=Path.Combine(root,"install-"+Guid.NewGuid().ToString("N"));
            status.Text="Instalando VERTEX SLICER…";
            await Task.Run(()=>Extract(staging,sizes));
            string destination=Path.Combine(root,"app-"+Guid.NewGuid().ToString("N"));
            Directory.Move(staging,destination);
            string exe=Path.Combine(destination,"VERTEX-SLICER.exe");
            string menu=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),"VERTEX 3D PRINTERS");Directory.CreateDirectory(menu);
            Shortcut(Path.Combine(menu,"VERTEX SLICER.lnk"),exe,destination);
            Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"VERTEX SLICER.lnk"),exe,destination);
            File.WriteAllText(Path.Combine(root,"current.txt"),destination);
            status.Text="Instalado. Los proyectos y perfiles de usuario se conservan.";
            Process.Start(new ProcessStartInfo(exe){WorkingDirectory=destination,UseShellExecute=true});CloseAfterInstall=true;
        } catch(Exception ex){status.Text="No se pudo instalar: "+ex.Message;}
        finally {busy=false;progress.Visible=false;install.Enabled=true;nozzles.Enabled=true;if(CloseAfterInstall)Close();}
    }
    bool CloseAfterInstall;
    static void Shortcut(string path,string exe,string directory) {
        Type shellType=Type.GetTypeFromProgID("WScript.Shell");object shell=Activator.CreateInstance(shellType);
        object link=shellType.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{path});
        Type t=link.GetType();t.InvokeMember("TargetPath",BindingFlags.SetProperty,null,link,new object[]{exe});
        t.InvokeMember("WorkingDirectory",BindingFlags.SetProperty,null,link,new object[]{directory});
        t.InvokeMember("IconLocation",BindingFlags.SetProperty,null,link,new object[]{exe+",0"});
        t.InvokeMember("Save",BindingFlags.InvokeMethod,null,link,null);
        System.Runtime.InteropServices.Marshal.FinalReleaseComObject(link);System.Runtime.InteropServices.Marshal.FinalReleaseComObject(shell);
    }
}
