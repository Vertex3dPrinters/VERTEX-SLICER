using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

static class VertexDistribution {
    public static readonly string Data=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"VERTEXSlicer");
    public static readonly string Manifest=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"distribution.json");
    public static bool Bundled {get{return File.Exists(Manifest);}}
    public static string Executable {get{return Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"PrusaSlicer","prusa-slicer.exe");}}
    public static string Version {get{return new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(Manifest))["version"].ToString();}}
    public static void Prepare() {
        if(!File.Exists(Executable))throw new IOException("Falta el motor incluido. Reinstala VERTEX SLICER.");
        AssertNotRunning();
        string choices=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"nozzles.txt");
        string[] nozzles=File.Exists(choices)?File.ReadAllLines(choices).Where(n=>Engine.Nozzles.Contains(n)).ToArray():Engine.Nozzles;
        if(nozzles.Length==0)throw new IOException("Selecciona al menos una boquilla en el instalador.");
        string marker=Path.Combine(Data,"vertex-ready");
        string profileVersion="3:system:"+String.Join(",",nozzles);
        if(File.Exists(marker) && File.ReadAllText(marker)==profileVersion) {
            RefreshCatalog();
            return;
        }
        Directory.CreateDirectory(Data);
        string original=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"PrusaSlicer");
        // Only presets are imported. Accounts, credentials and global preferences stay outside VERTEX.
        foreach(string kind in new[]{"filament","vendor"}) {
            string source=Path.Combine(original,kind),target=Path.Combine(Data,kind);
            Directory.CreateDirectory(target);
            if(Directory.Exists(source))foreach(string file in Directory.GetFiles(source,"*.ini")) {
                string destination=Path.Combine(target,Path.GetFileName(file));
                if(!File.Exists(destination))File.Copy(file,destination);
            }
        }
        string ini=Path.Combine(Data,"PrusaSlicer.ini");
        if(!File.Exists(ini)) {
            string selected="";
            if(File.Exists(Path.Combine(original,"PrusaSlicer.ini"))) {
                var config=Engine.Parse(File.ReadAllText(Path.Combine(original,"PrusaSlicer.ini")));
                if(config.ContainsKey("filaments"))selected="\n[filaments]\n"+String.Join("\n",config["filaments"].Where(p=>p.Value=="1").Select(p=>p.Key+" = 1"));
            }
            string upstream=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(Manifest))["upstream"].ToString();
            File.WriteAllText(ini,"version = "+upstream+"\nversion_system_info_sent = "+upstream+"\nview_mode = simple\nshow_splash_screen = 1\nversion_check = 0\nnotify_release = none\nlabel_clr_modified = #367A1A\nlabel_clr_sys = #367A1A\n"+selected,new UTF8Encoding(false));
        }
        // This folder is new and belongs to VERTEX; another PrusaSlicer instance uses its own data.
        Engine.Install(Data,nozzles,true);
        var prepared=Engine.Parse(File.ReadAllText(ini));
        if(!prepared.ContainsKey("presets")) {
            string nozzle=nozzles.Contains("0.4")?"0.4":nozzles[0];
            string print=Directory.GetFiles(Path.Combine(Data,"print"),"*.ini").Select(Path.GetFileNameWithoutExtension).Where(n=>n.EndsWith("VERTEX XL "+nozzle+" mm")).OrderBy(n=>n.Contains("QUALITY")?0:1).ThenBy(n=>n).First();
            File.AppendAllText(ini,"\n[presets]\nprinter = VERTEX XL "+nozzle+" mm\nprint = "+print+"\nfilament = PLA - VERTEX XL "+nozzle+" mm\n");
        }
        InstallSystemCatalog(Data,nozzles);
        File.WriteAllText(marker,profileVersion);
    }
    // Older launchers keyed the ready marker only on nozzle selection.
    // Only migrate known stock catalogs. Custom catalogs are left untouched.
    static string HashOf(string path) {
        using(var sha=SHA256.Create())using(var stream=File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","");
    }
    public static void RefreshCatalog() {
        if(!Bundled || !File.Exists(Path.Combine(Data,"PrusaSlicer.ini")))return;
        if(RefreshCatalogPair(Data,"8E4907B3CE5C3FA59E2220AA1916180551AC856C6316A5FB30F377D74B354BA6",
            "190CB867F797AE2F71A5076F2501C1E1CAEB2314A439C52E10D4B413027E81B6")!=null)return;
        if(RefreshCatalogPair(Data,"4C76704BE74FD76544CAE887ECF4B6CB58E3C3E48A8227507301AA34E0744B3B",
            "D09BFA76A58A3380C336CC12D6E17AAAA06148FF63820D677FBE6D41CD443095")!=null)return;
        RefreshCatalogPair(Data,"D6A17290545B7375B0C4057EB37E98C5CF36E63ECA0BFC1C13B985DF5F76DBCF",
            "42FAE6B7BB78BACE26440ED6FE6BF69B9B45634D07B3341C2E892ED756EF5359");
    }
    static string RefreshCatalogPair(string root,string iniHash,string idxHash) {
        string ini=Path.Combine(root,"vendor","Vertex.ini"),idx=Path.Combine(root,"vendor","Vertex.idx");
        if(!File.Exists(ini) || !File.Exists(idx) || HashOf(ini)!=iniHash || HashOf(idx)!=idxHash)return null;
        string folder=Path.Combine(Path.GetDirectoryName(Executable),"resources","profiles");
        var writes=new Dictionary<string,byte[]>();
        foreach(string name in new[]{"Vertex.ini","Vertex.idx"})writes["vendor/"+name]=File.ReadAllBytes(Path.Combine(folder,name));
        var settings=Path.Combine(root,"PrusaSlicer.ini");
        string previous=File.ReadAllText(settings);
        string migrated=RenameStockFilaments(previous);
        if(migrated!=previous)writes["PrusaSlicer.ini"]=new UTF8Encoding(false).GetBytes(migrated);
        return Engine.ApplyFiles(root,writes,new string[0]);
    }
    static string RenameStockFilaments(string text) {
        const string known=@"(?:PLA|PETG) - VERTEX (?:XL|L) (?:0\.25|0\.4|0\.6|0\.8) mm";
        // Keep comments, paths, unrelated names and all other settings byte-for-byte.
        return System.Text.RegularExpressions.Regex.Replace(text,
            @"(?m)^([ \t]*(?:(?:filament(?:_\d+)?|last_filament)[ \t]*=[ \t]*)?)Prusament ("+known+@")(?=[ \t]*(?:=|\r?$))","$1$2");
    }
    public static void TestCatalogRefresh(string test) {
        if(!Bundled)return;
        string original="[filaments]\r\nPrusament PLA - VERTEX XL 0.6 mm = 1\r\n[presets]\r\nfilament = Prusament PLA - VERTEX XL 0.6 mm\r\n";
        if(RenameStockFilaments(original)!=original.Replace("Prusament ","") ||
           RenameStockFilaments("filament = Prusament PLA custom")!="filament = Prusament PLA custom")
            throw new IOException("Selección de material incorrecta.");
        string root=Path.Combine(test,"catalog-refresh");
        Directory.CreateDirectory(Path.Combine(root,"vendor"));
        string ini=Path.Combine(root,"vendor","Vertex.ini"),idx=Path.Combine(root,"vendor","Vertex.idx");
        string user=Path.Combine(root,"PrusaSlicer.ini");
        File.WriteAllText(user,"[presets]\nprinter = VERTEX XL 0.6 mm\n");
        File.WriteAllText(ini,"[vendor]\nconfig_version = 1.0.0\n");
        File.WriteAllText(idx,"1.0.0");
        string a=HashOf(ini),b=HashOf(idx),before=HashOf(user);
        if(RefreshCatalogPair(root,b,a)!=null)throw new IOException("Custom catalog replaced");
        string backup=RefreshCatalogPair(root,a,b);
        if(backup==null || HashOf(Path.Combine(backup,"previous","vendor","Vertex.ini"))!=a ||
           HashOf(user)!=before || HashOf(ini)==a || HashOf(idx)==b || RefreshCatalogPair(root,a,b)!=null)
            throw new IOException("Catalog migration failed");
    }
    public static void InstallSystemCatalog(string root,string[] nozzles) {
        string resources=Path.Combine(Path.GetDirectoryName(Executable),"resources","profiles");
        string catalog=Path.Combine(resources,"Vertex.ini"),index=Path.Combine(resources,"Vertex.idx");
        if(!File.Exists(catalog) || !File.Exists(index))throw new IOException("Falta el catálogo de sistema VERTEX.");
        var system=Engine.Parse(File.ReadAllText(catalog));
        var writes=new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
        var removals=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(var section in system.Keys.Where(k=>k.Contains(":"))) {
            int colon=section.IndexOf(':');string kind=section.Substring(0,colon),name=section.Substring(colon+1);
            if(kind=="printer" || kind=="print" || (kind=="filament" && name.Contains(" - VERTEX ")))
                removals.Add(kind+"/"+name+".ini");
            if(kind=="filament" && (name.StartsWith("PLA - VERTEX ") || name.StartsWith("PETG - VERTEX ")))
                removals.Add("filament/Prusament "+name+".ini");
        }
        string vendors=Path.Combine(root,"vendor");Directory.CreateDirectory(vendors);
        foreach(string file in Directory.GetFiles(vendors,"*.ini"))removals.Add("vendor/"+Path.GetFileName(file));
        writes["vendor/Vertex.ini"]=File.ReadAllBytes(catalog);writes["vendor/Vertex.idx"]=File.ReadAllBytes(index);
        string ini=Path.Combine(root,"PrusaSlicer.ini");var config=Engine.Parse(RenameStockFilaments(File.ReadAllText(ini)));
        foreach(string section in config.Keys.Where(k=>k.StartsWith("vendor:")).ToArray())config.Remove(section);
        config["vendor:Vertex"]=new Dictionary<string,string>{{"model:VERTEX_XL",String.Join(";",nozzles)},{"model:VERTEX_L",String.Join(";",nozzles)}};
        config[""]["show_login_button"]="0";config[""]["preset_update"]="0";config[""]["notify_release"]="none";
        if(!config.ContainsKey("filaments"))config["filaments"]=new Dictionary<string,string>();
        foreach(string section in system.Keys.Where(k=>k.StartsWith("filament:") && k.Contains(" - VERTEX ")))
            config["filaments"][section.Substring(9)]="1";
        foreach(string file in Directory.GetFiles(Path.Combine(root,"filament"),"*.ini")) {
            string relative="filament/"+Path.GetFileName(file);
            if(!removals.Contains(relative) && Path.GetFileName(file).Contains(" - VERTEX XL ")) {
                string text=File.ReadAllText(file).Replace("printer_model==\"VERTEX_XL\"","(printer_model==\"VERTEX_XL\" or printer_model==\"VERTEX_L\")");
                writes[relative]=new UTF8Encoding(false).GetBytes(text);
            }
        }
        string prepared=String.Join("\n",config.Select(section=>(section.Key.Length==0?"":"["+section.Key+"]\n")+String.Join("\n",section.Value.Select(p=>p.Key+" = "+p.Value))+"\n"));
        writes["PrusaSlicer.ini"]=new UTF8Encoding(false).GetBytes(prepared);
        Engine.ApplyFiles(root,writes,removals);
    }
    public static void AssertNotRunning() {
        foreach(var running in Process.GetProcessesByName("prusa-slicer"))using(running) {
            string file;
            try {file=running.MainModule.FileName;}
            catch(System.ComponentModel.Win32Exception){throw new IOException("Cierra las otras sesiones del laminador antes de abrir VERTEX SLICER.");}
            string parent=Path.GetDirectoryName(Path.GetDirectoryName(file));
            if(File.Exists(Path.Combine(parent,"distribution.json")))throw new IOException("Guarda y cierra la sesión anterior de VERTEX SLICER. No se ha cerrado tu proyecto.");
        }
    }
    public static async Task<Dictionary<string,object>> CheckUpdate() {
        ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;
        return await Task.Run(()=>{
            var request=(HttpWebRequest)WebRequest.Create("https://api.github.com/repos/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases?per_page=100");
            request.UserAgent="VERTEX-SLICER";request.Timeout=20000;
            using(var response=request.GetResponse())using(var reader=new StreamReader(response.GetResponseStream())) {
                return SelectUpdate(reader.ReadToEnd(),Version);
            }
        });
    }
    public static Dictionary<string,object> SelectUpdate(string json,string current) {
        var releases=new JavaScriptSerializer{MaxJsonLength=4000000}.DeserializeObject(json) as object[];
        var choices=new List<Dictionary<string,object>>();
        foreach(Dictionary<string,object> release in releases) {
            System.Version version;
            string tag=release["tag_name"].ToString();
            if((bool)release["draft"] || (bool)release["prerelease"] || !tag.StartsWith("vertex-slicer-") || !System.Version.TryParse(tag.Substring(14),out version) || version<=new System.Version(current))continue;
            foreach(Dictionary<string,object> asset in (object[])release["assets"]) {
                string name=asset["name"].ToString();
                object digest;
                if(name=="VERTEX-SLICER-Setup-"+version+".exe" && asset.TryGetValue("digest",out digest) && digest!=null && System.Text.RegularExpressions.Regex.IsMatch(digest.ToString(),"^sha256:[a-f0-9]{64}$")) {
                    asset["vertex_version"]=version.ToString();choices.Add(asset);
                }
            }
        }
        return choices.OrderByDescending(a=>new System.Version(a["vertex_version"].ToString())).FirstOrDefault();
    }
    public static void SelfTest() {
        string asset="{\"name\":\"VERTEX-SLICER-Setup-2.9.7.1.exe\",\"digest\":\"sha256:"+new string('a',64)+"\"}";
        string stable="[{\"tag_name\":\"vertex-slicer-2.9.7.1\",\"draft\":false,\"prerelease\":false,\"assets\":["+asset+"]}]";
        if(SelectUpdate(stable,"2.9.6.1")==null || SelectUpdate(stable,"2.9.7.1")!=null)throw new Exception("Update version selection failed");
        if(SelectUpdate(stable.Replace("\"prerelease\":false","\"prerelease\":true"),"2.9.6.1")!=null)throw new Exception("Prerelease offered");
        if(SelectUpdate(stable.Replace("\"draft\":false","\"draft\":true"),"2.9.6.1")!=null)throw new Exception("Draft offered");
        if(SelectUpdate(stable.Replace("sha256:","invalid:"),"2.9.6.1")!=null)throw new Exception("Unverifiable update offered");
        if(SelectUpdate(stable.Replace("VERTEX-SLICER-Setup-","Firmware-"),"2.9.6.1")!=null)throw new Exception("Firmware asset offered");
    }
    public static async Task<string> DownloadUpdate(Dictionary<string,object> asset) {
        string url=asset["browser_download_url"].ToString();
        if(!url.StartsWith("https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases/download/",StringComparison.Ordinal))throw new IOException("Origen de actualización incorrecto.");
        string file=Path.Combine(DesktopRuntime.Cache,"VERTEX-SLICER-Setup-"+asset["vertex_version"]+".exe"),temp=file+".part";
        await Task.Run(()=>{
            try {
                var request=(HttpWebRequest)WebRequest.Create(url);request.UserAgent="VERTEX-SLICER";request.Timeout=60000;request.ReadWriteTimeout=60000;
                using(var response=request.GetResponse())using(var input=response.GetResponseStream())using(var output=File.Create(temp)) {
                    byte[] buffer=new byte[1024*1024];int count;long size=0;
                    while((count=input.Read(buffer,0,buffer.Length))>0){size+=count;if(size>2000000000)throw new IOException("Actualización demasiado grande.");output.Write(buffer,0,count);}
                }
                string hash;using(var input=File.OpenRead(temp))using(var sha=SHA256.Create())hash=BitConverter.ToString(sha.ComputeHash(input)).Replace("-","").ToLowerInvariant();
                if("sha256:"+hash!=asset["digest"].ToString())throw new IOException("La actualización no supera la verificación SHA-256.");
                if(File.Exists(file))File.Replace(temp,file,null);else File.Move(temp,file);
            } finally {if(File.Exists(temp))File.Delete(temp);}
        });
        return file;
    }
}