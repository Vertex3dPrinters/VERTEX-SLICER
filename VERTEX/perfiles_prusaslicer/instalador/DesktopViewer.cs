using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

static class DesktopRuntime {
    public static readonly string Cache=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"VERTEX XL","desktop");
    public static void Bootstrap(){Directory.CreateDirectory(Cache);}
    static bool Listening() {
        // Windows may take longer to refuse a loopback connection than the HTTP timeout.
        return System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties()
            .GetActiveTcpListeners().Any(e=>e.Port==8765 &&
                (e.Address.Equals(IPAddress.Loopback) || e.Address.Equals(IPAddress.Any) || e.Address.Equals(IPAddress.IPv6Any)));
    }
    public static bool Probe() {
        if(!Listening())return false;
        try {
            var request=(HttpWebRequest)WebRequest.Create("http://127.0.0.1:8765/api/state");request.Proxy=null;request.Timeout=4000;request.ReadWriteTimeout=4000;
            using(var response=request.GetResponse())using(var reader=new StreamReader(response.GetResponseStream())) {
                var data=new JavaScriptSerializer{MaxJsonLength=16000000}.Deserialize<System.Collections.Generic.Dictionary<string,object>>(reader.ReadToEnd());
                object app;if(data.TryGetValue("application",out app) && (string)app=="vertex-xl-local-viewer")return true;
                throw new IOException("El puerto 8765 está ocupado por otro servicio.");
            }
        } catch(WebException ex) {
            if(!Listening())return false;
            throw new IOException("El servicio local no responde correctamente. No se abrirá otra conexión USB.",ex);
        }
    }
    public static void Start(string port) {
        using(var guard=new Mutex(false,"Local\\VertexXLDesktopViewerStart")) {
            if(!guard.WaitOne(20000))throw new IOException("Hay otro inicio del visor en curso.");
            try {
                if(Probe())return;
                string hash;
                using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("viewer.zip"))
                    hash=BitConverter.ToString(System.Security.Cryptography.SHA256.Create().ComputeHash(input)).Replace("-","").Substring(0,16);
                string root=Path.Combine(Cache,"viewer-"+hash);
                if(!File.Exists(Path.Combine(root,"ready"))) {
                    Directory.CreateDirectory(root);
                    using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("viewer.zip"))using(var zip=new ZipArchive(input,ZipArchiveMode.Read))
                        foreach(var entry in zip.Entries) {
                            string target=Path.GetFullPath(Path.Combine(root,entry.FullName));
                            if(!target.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Ruta de recurso incorrecta");
                            Directory.CreateDirectory(Path.GetDirectoryName(target));
                            using(var source=entry.Open())using(var dest=File.Create(target))source.CopyTo(dest);
                        }
                    File.WriteAllText(Path.Combine(root,"ready"),hash);
                }
                string server=Path.Combine(root,"viewer-service.py");
                var start=new ProcessStartInfo(Path.Combine(root,"python","python.exe"),"-u \""+server+"\" --port "+port) {WorkingDirectory=Path.Combine(root,"visor3d"),UseShellExecute=false,CreateNoWindow=true};
                start.EnvironmentVariables["VERTEX_VIEWER_LANGUAGE"]=System.Globalization.CultureInfo.CurrentUICulture.Name;
                start.EnvironmentVariables["VERTEX_SLICER_DATA"]=VertexDistribution.Data;
                using(var archive=Assembly.GetExecutingAssembly().GetManifestResourceStream("viewer.zip"))
                using(var zip=new ZipArchive(archive,ZipArchiveMode.Read)) {
                    var digest=zip.GetEntry("programmer.sha256");
                    if(digest!=null)using(var reader=new StreamReader(digest.Open()))
                        start.EnvironmentVariables["VERTEX_AVR_SHA256"]=reader.ReadToEnd().Trim();
                }
                var process=new Process{StartInfo=start};
                process.Start();
                for(int i=0;i<60;i++) {
                    if(process.HasExited)throw new IOException("El servidor no arrancó. Consulta "+Path.Combine(root,"viewer-service.log"));
                    if(Probe())return;
                    Thread.Sleep(250);
                }
                throw new IOException("El visor tarda en iniciar. Vuelve a intentarlo; no se ha detenido ningún servicio.");
            } finally {guard.ReleaseMutex();}
        }
    }
}

