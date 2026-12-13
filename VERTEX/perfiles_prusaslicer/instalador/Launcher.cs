using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

static class Launcher {
    [STAThread] static void Main(string[] args) {
        WindowsTaskbar.IdentifyProcess();
        if(args.Length==2 && args[0]=="--self-test") {
            try{Engine.SelfTest(args[1]);VertexDistribution.TestCatalogRefresh(args[1]);}catch(Exception ex){File.WriteAllText(args[1]+"-FAIL.txt",ex.ToString());Environment.ExitCode=1;}return;
        }
        if(args.Length==1 && args[0]=="--refresh-catalog") {
            try { VertexDistribution.AssertNotRunning();VertexDistribution.RefreshCatalog(); }
            catch(Exception ex){File.WriteAllText(Path.Combine(Path.GetTempPath(),"VERTEX-catalog-error.txt"),ex.ToString());Environment.ExitCode=1;}
            return;
        }
        if(args.Length==1 && args[0]=="--start-viewer"){StartViewer();return;}
        Application.EnableVisualStyles();
        try {
            if(!VertexDistribution.Bundled)throw new IOException("Utiliza el instalador completo de VERTEX SLICER.");
            if(args.Length==1 && args[0]=="--check-updates"){ShowUpdates(false).GetAwaiter().GetResult();return;}
            string[] files=args.Select(Path.GetFullPath).ToArray();
            if(files.Any(f=>!File.Exists(f)))throw new IOException("No se encuentra el archivo para laminar.");
            bool first;
            using(var guard=new Mutex(true,"Local\\VERTEX3DPrintersDesktop",out first)) {
                if(!first){MessageBox.Show("VERTEX SLICER ya está abierto.","VERTEX 3D PRINTERS");return;}
                VertexDistribution.Prepare();
                Task.Run((Action)StartViewer);
                using(var native=Process.Start(new ProcessStartInfo(VertexDistribution.Executable,"--no-single-instance --datadir \""+VertexDistribution.Data+"\" "+String.Join(" ",files.Select(f=>"\""+f+"\""))) {UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(VertexDistribution.Executable)})) {
                    Task.Run(()=>ShowUpdates(true));
                    Task.Run(()=>FirmwareNotice(native));
                    native.WaitForExit();Environment.ExitCode=native.ExitCode;
                }
            }
        } catch(Exception ex){MessageBox.Show(ex.Message,"VERTEX SLICER",MessageBoxButtons.OK,MessageBoxIcon.Error);Environment.ExitCode=1;}
    }
    // A passive notification only. All approvals and USB operations stay in the local viewer.
    static async Task FirmwareNotice(Process native) {
        while(!native.HasExited) {
            await Task.Delay(15000).ConfigureAwait(false);
            try {
                var request=(System.Net.HttpWebRequest)System.Net.WebRequest.Create("http://127.0.0.1:8765/api/firmware");
                request.Proxy=null;request.Timeout=1500;request.AllowAutoRedirect=false;
                using(var response=request.GetResponse())using(var text=new StreamReader(response.GetResponseStream())) {
                    if(response.ContentLength<0 || response.ContentLength>64000)continue;
                    var state=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(text.ReadToEnd());
                    if((string)state["phase"]!="available")continue;
                    string model=(string)state["model"],target=(string)state["target"];
                    if((model!="XL" && model!="L") || !System.Text.RegularExpressions.Regex.IsMatch(target,@"^\d+\.\d+\.\d+-\d+$"))continue;
                    using(var icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath))
                    using(var notice=new NotifyIcon{Icon=icon,Text="VERTEX SLICER",Visible=true}) {
                        notice.ShowBalloonTip(12000,"VERTEX "+model+" · Firmware "+target,"Disponible para Einsy y E3D V6. Abre Ayuda › Actualizar firmware por USB.",ToolTipIcon.Info);
                        await Task.Delay(15000).ConfigureAwait(false);
                    }
                    return;
                }
            } catch(Exception ex) { Trace.TraceInformation(ex.Message); }
        }
    }
    static void StartViewer() {
        try {
            DesktopRuntime.Bootstrap();
            DesktopRuntime.Start("auto");
        } catch(Exception ex) {
            // Viewer availability must never block the native slicer.
            try {File.WriteAllText(Path.Combine(DesktopRuntime.Cache,"viewer-start-error.log"),DateTime.UtcNow.ToString("o")+" "+ex);}
            catch(Exception logError){Trace.TraceError(logError.ToString());}
        }
    }
    static async Task ShowUpdates(bool silent) {
        try {
            var release=await VertexDistribution.CheckUpdate().ConfigureAwait(false);
            if(release==null){if(!silent)MessageBox.Show("No hay actualizaciones de VERTEX SLICER posteriores a "+VertexDistribution.Version,"VERTEX SLICER");return;}
            if(MessageBox.Show("Disponible VERTEX SLICER "+release["vertex_version"]+". Guarda tus proyectos antes de actualizar. ¿Descargar y abrir el instalador verificado?","VERTEX SLICER",MessageBoxButtons.YesNo,MessageBoxIcon.Information)!=DialogResult.Yes)return;
            string installer=await VertexDistribution.DownloadUpdate(release).ConfigureAwait(false);
            Process.Start(new ProcessStartInfo(installer){UseShellExecute=true});
        } catch(Exception ex){if(!silent)MessageBox.Show("No se pudo actualizar: "+ex.Message,"VERTEX SLICER",MessageBoxButtons.OK,MessageBoxIcon.Warning);}
    }
}
