using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

static class Engine {
    public static readonly string[] Nozzles = { "0.25", "0.4", "0.6", "0.8" };
    public static Dictionary<string, Dictionary<string,string>> Parse(string text) {
        var result = new Dictionary<string, Dictionary<string,string>>();
        string section = ""; result[section] = new Dictionary<string,string>();
        foreach (string raw in text.Split('\n')) {
            string line = raw.Trim();
            if (line.StartsWith("#") || line.Length == 0) continue;
            if (line.StartsWith("[") && line.EndsWith("]")) {
                section = line.Substring(1,line.Length-2);
                if (!result.ContainsKey(section)) result[section] = new Dictionary<string,string>();
            } else {
                int split = line.IndexOf('=');
                if (split > 0) result[section][line.Substring(0,split).Trim()] = line.Substring(split+1).Trim();
            }
        }
        return result;
    }
    static string Flat(Dictionary<string,string> data) {
        return String.Join("\n",data.OrderBy(p=>p.Key).Select(p=>p.Key+" = "+p.Value))+"\n";
    }
    static string Get(Dictionary<string,string> data,string key) { string v; return data.TryGetValue(key,out v)?v:""; }
    static Dictionary<string,string> Resolve(string name, Dictionary<string,Dictionary<string,string>> all, HashSet<string> trail) {
        if (!trail.Add(name)) throw new InvalidDataException("Herencia circular de filamento: "+name);
        if (!all.ContainsKey(name)) throw new InvalidDataException("Falta el filamento heredado: "+name);
        var data = new Dictionary<string,string>();
        foreach(string parent in Get(all[name],"inherits").Split(';').Select(s=>s.Trim().Trim('"')).Where(s=>s.Length>0))
            foreach(var pair in Resolve(parent,all,trail)) data[pair.Key] = pair.Value;
        foreach(var pair in all[name]) data[pair.Key] = pair.Value;
        trail.Remove(name); return data;
    }
    static Dictionary<string,byte[]> Payload() {
        var files = new Dictionary<string,byte[]>();
        using(var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("profiles.zip"))
        using(var zip = new ZipArchive(input,ZipArchiveMode.Read))
            foreach(var entry in zip.Entries) using(var stream = entry.Open()) using(var buffer = new MemoryStream()) {
                stream.CopyTo(buffer); files[entry.FullName] = buffer.ToArray();
            }
        return files;
    }
    static string FileName(string name) {
        string clean = String.Concat(name.Select(c=>Path.GetInvalidFileNameChars().Contains(c)?'_':c)).Trim().TrimEnd('.');
        if (clean.Length>180) clean=clean.Substring(0,140)+"-"+BitConverter.ToString(System.Security.Cryptography.SHA256.Create().ComputeHash(Encoding.UTF8.GetBytes(name))).Replace("-","").Substring(0,16);
        return clean+".ini";
    }
    public static string Install(string root,string[] nozzles,bool allowRunningOtherInstances=false,int failAfter=-1) {
        root = Path.GetFullPath(root);
        if (nozzles.Length==0 || nozzles.Any(n=>!Nozzles.Contains(n))) throw new InvalidDataException("Selecciona al menos una boquilla.");
        if (!File.Exists(Path.Combine(root,"PrusaSlicer.ini"))) throw new InvalidDataException("La carpeta no contiene PrusaSlicer.ini. Inicia PrusaSlicer una vez o selecciona su carpeta de configuración.");
        if (!allowRunningOtherInstances && Process.GetProcesses().Any(p=>p.ProcessName.StartsWith("prusa-slicer",StringComparison.OrdinalIgnoreCase)))
            throw new IOException("Guarda tu proyecto y cierra PrusaSlicer antes de instalar. Después pulsa Instalar otra vez.");
        var payload=Payload(); var writes=new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
        Action<string,string> put=(path,text)=>writes[path]=new UTF8Encoding(false).GetBytes(text);
        string assets=Path.Combine(root,"vertex-xl","assets");
        foreach(var f in payload.Where(f=>f.Key.StartsWith("assets/"))) writes["vertex-xl/assets/"+Path.GetFileName(f.Key)] = f.Value;
        foreach(string n in nozzles) {
            string printer="VERTEX XL "+n+" mm";
            var bundle=Parse(Encoding.UTF8.GetString(payload["VERTEX_XL_"+n+"mm.ini"]));
            foreach(var item in bundle.Where(s=>s.Key.Contains(":"))) {
                int colon=item.Key.IndexOf(':'); string kind=item.Key.Substring(0,colon),name=item.Key.Substring(colon+1);
                if (!new[]{"printer","print","filament"}.Contains(kind)) throw new InvalidDataException("Tipo de perfil no admitido.");
                if(kind=="printer") {
                    item.Value["bed_custom_texture"]=Path.Combine(assets,"vertex_xl.svg").Replace('\\','/');
                    item.Value["bed_custom_model"]=Path.Combine(assets,"vertex_xl_bed.stl").Replace('\\','/');
                    if(Get(item.Value,"bed_shape")!="0x0,300x0,300x300,0x300" || Get(item.Value,"max_print_height")!="430") throw new InvalidDataException("Dimensiones incorrectas en el paquete.");
                }
                put(kind+"/"+FileName(name),Flat(item.Value));
            }
        }
        var all = new Dictionary<string,Dictionary<string,string>>();
        string vendor=Path.Combine(root,"vendor");
        if(Directory.Exists(vendor)) foreach(string f in Directory.GetFiles(vendor,"*.ini"))
            foreach(var item in Parse(File.ReadAllText(f)).Where(s=>s.Key.StartsWith("filament:"))) all[item.Key.Substring(9)]=item.Value;
        string materialDir=Path.Combine(root,"filament");
        var selected = new HashSet<string>();
        if(Directory.Exists(materialDir)) foreach(string f in Directory.GetFiles(materialDir,"*.ini")) {
            string name=Path.GetFileNameWithoutExtension(f);
            if(name.IndexOf("VERTEX XL",StringComparison.OrdinalIgnoreCase)>=0) continue;
            all[name]=Parse(File.ReadAllText(f))[""]; selected.Add(name);
        }
        var app=Parse(File.ReadAllText(Path.Combine(root,"PrusaSlicer.ini")));
        if(app.ContainsKey("filaments")) foreach(var p in app["filaments"].Where(p=>p.Value=="1")) selected.Add(p.Key);
        var report=new List<string>(); int clones=0;
        foreach(string name in selected.OrderBy(s=>s)) {
            if(name.IndexOf("VERTEX XL",StringComparison.OrdinalIgnoreCase)>=0 || name.IndexOf("VERTEX L ",StringComparison.OrdinalIgnoreCase)>=0)continue;
            if(!all.ContainsKey(name)) {report.Add("No encontrado en los paquetes locales: "+name); continue;}
            Dictionary<string,string> original;
            try {original=Resolve(name,all,new HashSet<string>());} catch(InvalidDataException ex) {report.Add(ex.Message);continue;}
            if(!original.ContainsKey("filament_diameter") || Get(original,"filament_diameter").Split(',')[0]!="1.75") {report.Add("Omitido, no es filamento de 1,75 mm: "+name);continue;}
            if(VertexDistribution.Bundled && Path.GetFileName(name)==name && File.Exists(Path.Combine(materialDir,name+".ini"))) {
                var flattened=new Dictionary<string,string>(original);flattened.Remove("inherits");put("filament/"+name+".ini",Flat(flattened));
            }
            foreach(string n in nozzles) {
                var data=new Dictionary<string,string>(original);
                foreach(string key in new[]{"inherits","alias","renamed_from","compatible_printers","compatible_prints","compatible_prints_condition"}) data.Remove(key);
                string clone=name+" - VERTEX XL "+n+" mm";
                data["filament_settings_id"]=clone;
                data["compatible_printers_condition"]="printer_model==\"VERTEX_XL\" and nozzle_diameter[0]=="+n+" and ! single_extruder_multi_material";
                // Other printers' custom G-code may send unsupported motion or heater commands.
                data["start_filament_gcode"]=""; data["end_filament_gcode"]="";
                string type=Get(data,"filament_type").Trim('"');
                double cap=type=="PETG"?(n=="0.8"?20:n=="0.6"?15:8):15;
                double flow; if(!Double.TryParse(Get(data,"filament_max_volumetric_speed"),NumberStyles.Float,CultureInfo.InvariantCulture,out flow) || flow<=0 || flow>cap)
                    data["filament_max_volumetric_speed"]=cap.ToString(CultureInfo.InvariantCulture);
                string path="filament/"+FileName(clone);
                if(!writes.ContainsKey(path)) {put(path,Flat(data));clones++;}
            }
        }
        var removals=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(string kind in new[]{"printer","print","filament"}) {
            string dir=Path.Combine(root,kind); if(!Directory.Exists(dir))continue;
            foreach(string f in Directory.GetFiles(dir,"*.ini")) {
                var data=Parse(File.ReadAllText(f))[""];
                bool xl=Path.GetFileName(f).IndexOf("VERTEX XL",StringComparison.OrdinalIgnoreCase)>=0;
                bool chosen=nozzles.Any(n=>Get(data,"printer_settings_id").Contains("VERTEX XL "+n+" mm") || Get(data,"compatible_printers_condition").Contains("nozzle_diameter[0]=="+n) || Get(data,"compatible_printers").Contains("VERTEX XL "+n+" mm"));
                if(xl && chosen)removals.Add(kind+"/"+Path.GetFileName(f));
            }
        }
        string backup=ApplyFiles(root,writes,removals,failAfter);
        string summary="Instalación terminada.\r\nBoquillas: "+String.Join(", ",nozzles)+" mm\r\nCopias adicionales de filamentos: "+clones+"\r\nCopia de seguridad: "+backup+"\r\n\r\n"+String.Join("\r\n",report)+"\r\nAbre PrusaSlicer y selecciona VERTEX XL. Los filamentos originales no se han modificado.";
        File.WriteAllText(Path.Combine(backup,"resultado.txt"),summary);
        return summary;
    }
    public static string ApplyFiles(string root,Dictionary<string,byte[]> writes,IEnumerable<string> removals,int failAfter=-1) {
        root=Path.GetFullPath(root);
        foreach(string relative in writes.Keys.Concat(removals))if(!Path.GetFullPath(Path.Combine(root,relative)).StartsWith(root.TrimEnd(Path.DirectorySeparatorChar)+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("Ruta de perfil fuera de la configuración.");
        string backup=Path.Combine(root,"vertex-xl","backups",DateTime.Now.ToString("yyyyMMdd-HHmmss-fff")+"-"+Guid.NewGuid().ToString("N").Substring(0,6));
        Directory.CreateDirectory(backup);
        var touched=writes.Keys.Concat(removals).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        var before=new Dictionary<string,byte[]>();
        foreach(string relative in touched) {
            string path=Path.Combine(root,relative); before[relative]=File.Exists(path)?File.ReadAllBytes(path):null;
            if(before[relative]!=null) {string dest=Path.Combine(backup,"previous",relative);Directory.CreateDirectory(Path.GetDirectoryName(dest));File.WriteAllBytes(dest,before[relative]);}
        }
        File.Copy(Path.Combine(root,"PrusaSlicer.ini"),Path.Combine(backup,"PrusaSlicer.ini"));
        File.WriteAllLines(Path.Combine(backup,"new-files.txt"),before.Where(p=>p.Value==null).Select(p=>p.Key));
        int count=0;
        try {
            foreach(string relative in removals)File.Delete(Path.Combine(root,relative));
            foreach(var f in writes) {
                string path=Path.Combine(root,f.Key);Directory.CreateDirectory(Path.GetDirectoryName(path));
                string temp=path+".vertex-tmp";
                try {File.WriteAllBytes(temp,f.Value);if(File.Exists(path))File.Replace(temp,path,null);else File.Move(temp,path);} finally {if(File.Exists(temp))File.Delete(temp);}
                if(++count==failAfter)throw new IOException("Fallo simulado");
            }
        } catch(Exception failure) {
            var errors=new List<string>();
            foreach(var f in before) try {
                string path=Path.Combine(root,f.Key);
                if(f.Value==null){if(File.Exists(path))File.Delete(path);}
                else if(!File.Exists(path) || !File.ReadAllBytes(path).SequenceEqual(f.Value))File.WriteAllBytes(path,f.Value);
            } catch(Exception ex) {errors.Add(f.Key+": "+ex.Message);}
            if(errors.Count>0)throw new IOException("No se pudo restaurar todo. Recupera la copia: "+backup+"\r\n"+String.Join("\r\n",errors),failure);
            throw;
        }
        return backup;
    }
    public static void SelfTest(string target) {
        VertexDistribution.SelfTest();
        target=Path.GetFullPath(target);
        Directory.CreateDirectory(target);File.WriteAllText(Path.Combine(target,"PrusaSlicer.ini"),"version = 2.9.6\n[filaments]\nSelected PLA = 1\n");
        Directory.CreateDirectory(Path.Combine(target,"vendor")); Directory.CreateDirectory(Path.Combine(target,"filament"));
        File.WriteAllText(Path.Combine(target,"vendor","test.ini"),"[filament:*base*]\nfilament_diameter = 1.75\nfilament_type = PLA\ntemperature = 212\nfilament_max_volumetric_speed = 9\n[filament:Selected PLA]\ninherits = *base*\nstart_filament_gcode = UNSAFE\n");
        File.WriteAllText(Path.Combine(target,"filament","User PETG.ini"),"filament_diameter = 1.75\nfilament_type = PETG\ntemperature = 243\nfilament_max_volumetric_speed = 0\nfilament_notes = \"Quoted notes\\nsecond line\"\n");
        byte[] config=File.ReadAllBytes(Path.Combine(target,"PrusaSlicer.ini"));
        Install(target,new[]{"0.6","0.8"},true);
        if(Directory.GetFiles(Path.Combine(target,"printer")).Length!=2 || Directory.GetFiles(Path.Combine(target,"print")).Length!=9)throw new Exception("Selección incorrecta");
        var clone=Parse(File.ReadAllText(Path.Combine(target,"filament","Selected PLA - VERTEX XL 0.8 mm.ini")))[""];
        var petg=Parse(File.ReadAllText(Path.Combine(target,"filament","User PETG - VERTEX XL 0.8 mm.ini")))[""];
        if(petg["filament_notes"]!="\"Quoted notes\\nsecond line\"")throw new Exception("Quoted material notes were changed");
        if(clone["temperature"]!="212" || clone["start_filament_gcode"]!="" || clone["filament_max_volumetric_speed"]!="9")throw new Exception("Herencia de filamento incorrecta");
        var files=Directory.GetFiles(target,"*.ini",SearchOption.AllDirectories).Where(f=>!f.Contains("backups")).ToDictionary(f=>f,f=>File.ReadAllBytes(f));
        Install(target,new[]{"0.6","0.8"},true);
        foreach(var f in files)if(!File.ReadAllBytes(f.Key).SequenceEqual(f.Value))throw new Exception("Reinstalación no idempotente");
        try {Install(target,new[]{"0.25"},true,3);throw new Exception("No se simuló el fallo");}catch(IOException){}
        foreach(var f in files)if(!File.ReadAllBytes(f.Key).SequenceEqual(f.Value))throw new Exception("Rollback incorrecto");
        if(File.Exists(Path.Combine(target,"printer","VERTEX XL 0.25 mm.ini")))throw new Exception("Rollback dejó perfiles");
        if(!File.ReadAllBytes(Path.Combine(target,"PrusaSlicer.ini")).SequenceEqual(config))throw new Exception("Configuración global alterada");
        Install(target,Nozzles,true);
        if(Directory.GetFiles(Path.Combine(target,"printer")).Length!=4 || Directory.GetFiles(Path.Combine(target,"print")).Length!=21)throw new Exception("Instalación completa incorrecta");
        foreach(string n in Nozzles) {
            var printer=Parse(File.ReadAllText(Path.Combine(target,"printer","VERTEX XL "+n+" mm.ini")))[""];
            foreach(string field in new[]{"bed_custom_texture","bed_custom_model"})
                if(!printer[field].StartsWith(target.Replace('\\','/')) || !File.Exists(printer[field]))throw new Exception("Asset no portable");
        }
        var cycle=new Dictionary<string,Dictionary<string,string>>();cycle["a"]=new Dictionary<string,string>{{"inherits","a"}};
        try{Resolve("a",cycle,new HashSet<string>());throw new Exception("Ciclo no detectado");}catch(InvalidDataException){}
        try{ApplyFiles(target,new Dictionary<string,byte[]>{{"../escape.ini",new byte[0]}},new string[0]);throw new Exception("Ruta externa aceptada");}catch(InvalidDataException){}
        if(VertexDistribution.Bundled) {
            VertexDistribution.InstallSystemCatalog(target,Nozzles);
            var migrated=Parse(File.ReadAllText(Path.Combine(target,"PrusaSlicer.ini")));
            if(!migrated.ContainsKey("vendor:Vertex") || Directory.GetFiles(Path.Combine(target,"printer"),"*.ini").Length!=0 || !File.Exists(Path.Combine(target,"vendor","Vertex.ini")))throw new Exception("Catálogo de sistema no instalado");
            if(!File.Exists(Path.Combine(target,"filament","User PETG.ini")))throw new Exception("Material personal perdido");
        }
        File.WriteAllText(Path.Combine(target,"PASS.txt"),"PASS: subset, all four nozzles/21 prints, relocated assets, inheritance, material preservation, idempotence, rollback, cycle, global config unchanged.");
    }
}

