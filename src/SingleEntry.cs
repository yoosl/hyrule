// Compiled only into the launcher. A small launcher still supports the portable ZIP.
using System;
using System.IO;
using System.Text;
using System.Reflection;
using System.Collections.Generic;
using System.Windows.Forms;
using AtlasDesktop;

static partial class UpdateHost {
    static bool single;
    const string marker="HYRULE.SFX01";
    static string EntryHome() {
        // A normal portable launcher has no appended payload. Treat a damaged
        // standalone package as an error, never as a portable directory.
        single=new FileInfo(Assembly.GetExecutingAssembly().Location).Length>2*1024*1024;
        if(!single) {
            // The small entry works in both a legacy folder and a portable ZIP.
            string nested=Path.Combine(folder,"data",".hyrule");
            if(File.Exists(Path.Combine(nested,"atlas-release.json"))||
               File.Exists(Path.Combine(nested,"Backup","previous.json"))) {
                return nested;
            }
            return Path.GetFullPath(folder);
        }
        // All modes, including diagnostics, exercise the same portable layout.
        return Path.Combine(Path.GetFullPath(folder),"data",".hyrule");
    }
    static void CheckRoot() {
        foreach(var dir in new[]{Directory.GetParent(home).FullName,home}) {
            if(Directory.Exists(dir)&&(File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("Invalid runtime directory.");
        }
    }
    static Release ReadPackage(FileStream input,out byte[] raw) {
        input.Position=input.Length-16;
        var reader=new BinaryReader(input);
        int length=reader.ReadInt32();
        if(length<=0||length>131072||Encoding.ASCII.GetString(reader.ReadBytes(12))!=marker)
            throw new InvalidDataException("Invalid hyrule.exe. Please download the complete file.");
        long start=input.Length-16-length;
        input.Position=start;
        raw=reader.ReadBytes(length);
        var release=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Release>(
            ReleaseTrust.Open(Encoding.ASCII.GetString(raw),false));
        foreach(var f in release.files.Values)start-=f.size;
        if(start<1024||start>2*1024*1024||release.brand!="hyrule")
            throw new InvalidDataException("Invalid payload size.");
        input.Position=start;
        return release;
    }
    static void Unpack(FileStream input,Release r,string stage) {
        var keys=new List<string>(r.files.Keys);
        keys.Sort(StringComparer.Ordinal);
        var buffer=new byte[131072];
        foreach(var k in keys) {
            var item=r.files[k];
            string dst=k=="program"?ProgramPath(r):Path.Combine(Assets,k);
            ValidatePath(dst);
            if(k!="program"&&File.Exists(dst)&&!ReleaseTrust.Match(dst,item))
                dst=Path.Combine(Assets,"updates",item.sha256,k);
            ValidatePath(dst);
            if(ReleaseTrust.Match(dst,item)){input.Seek(item.size,SeekOrigin.Current);continue;}
            if(stage!=null)dst=Path.Combine(stage,item.sha256);
            ValidatePath(dst);
            Directory.CreateDirectory(Path.GetDirectoryName(dst));
            string tmp=dst+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                    long left=item.size;
                    while(left>0) {
                        int count=input.Read(buffer,0,(int)Math.Min(left,buffer.Length));
                        if(count<=0)throw new EndOfStreamException();
                        output.Write(buffer,0,count);
                        left-=count;
                    }
                    output.Flush(true);
                }
                if(!ReleaseTrust.Match(tmp,item))throw new InvalidDataException("Invalid file: "+k);
                if(File.Exists(dst))File.Replace(tmp,dst,null);
                else File.Move(tmp,dst);
            } finally {if(File.Exists(tmp))File.Delete(tmp);}
        }
    }
    static bool Complete(Release r) {
        if(!ReleaseTrust.Match(ProgramPath(r),r.files["program"]))return false;
        foreach(var pair in r.files) {
            if(pair.Key=="program")continue;
            var f=pair.Value;
            var standard=Path.Combine(Assets,pair.Key);
            var updated=Path.Combine(Assets,"updates",f.sha256,pair.Key);
            ValidatePath(standard);ValidatePath(updated);
            if(!(File.Exists(standard)&&new FileInfo(standard).Length==f.size)&&
               !(File.Exists(updated)&&new FileInfo(updated).Length==f.size))return false;
        }
        return true;
    }
    static int InitializeSingle(string[] args,bool verify,bool check) {
        CheckRoot();
        using(var input=File.OpenRead(Assembly.GetExecutingAssembly().Location)) {
            byte[] raw;
            var r=ReadPackage(input,out raw);
            if(!check&&!verify&&(args.Length==1&&args[0]=="--uninstall"||
                    args.Length==0&&(Control.ModifierKeys&Keys.Shift)!=0))return RemoveSingle();
            string ownership=Path.Combine(home,".hyrule-single");
            ValidatePath(ownership);
            if(Directory.Exists(home)&&!File.Exists(ownership)&&Directory.GetFileSystemEntries(home).Length!=0)
                throw new IOException("The runtime directory is already in use.");
            if(!File.Exists(ownership)) {
                // Never claim pre-existing map files as ours during Shift-removal.
                bool shared=Directory.Exists(Assets)&&Directory.GetFileSystemEntries(Assets).Length!=0;
                Directory.CreateDirectory(home);
                Atomic(ownership,Encoding.ASCII.GetBytes(shared?marker+".shared":marker));
            }
            string owner=File.ReadAllText(ownership);
            if(owner!=marker&&owner!=marker+".shared")throw new IOException("Unknown runtime.");
            var gate=Path.Combine(work,"install.lock");
            ValidatePath(gate);
            Directory.CreateDirectory(work);
            using(var guard=new FileStream(gate,FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)) {
                ValidatePath(active);
                Release old=null;
                if(File.Exists(active)) {
                    try {old=ReleaseTrust.Read(active,false);}
                    catch {if(File.Exists(previous))return -1;throw;}
                }
                // Running the original download again must not undo an online update.
                if(old!=null&&old.Number>r.Number)return -1;
                if(old!=null&&old.Number==r.Number) {
                    if(old.files["program"].sha256!=r.files["program"].sha256)return -1;
                    if(!verify&&!check&&Complete(old))return -1;
                }
                if(old!=null&&old.Number<r.Number) {
                    string id;
                    using(var ms=new MemoryStream(raw))id=ReleaseTrust.Hash(ms);
                    var stage=Path.Combine(work,"stage",id);
                    try {ReleaseTrust.Open(Encoding.ASCII.GetString(raw),true);}
                    catch(InvalidDataException){return -1;}
                    Atomic(Path.Combine(stage,"release.json"),raw);
                    Unpack(input,r,stage);
                    return Apply(0,id);
                }
                Unpack(input,r,null);
                Atomic(active,raw);
            }
        }
        return -1;
    }

    // Shift + open. Never recursively erase an install tree or touch the game.
    static void RemoveAsset(string path,Asset f) {
        ValidatePath(path);
        if(ReleaseTrust.Match(path,f))File.Delete(path);
    }
    static void RemoveDownloads() {
        var stage=Path.Combine(work,"stage");
        ValidatePath(stage);
        if(!Directory.Exists(stage))return;
        foreach(var dir in Directory.GetDirectories(stage)) {
            if(!System.Text.RegularExpressions.Regex.IsMatch(Path.GetFileName(dir),@"\A[a-f0-9]{64}\z"))continue;
            var file=Path.Combine(dir,"release.json");
            ValidatePath(file);
            if(!File.Exists(file))continue;
            try {
                using(var stream=File.OpenRead(file))if(ReleaseTrust.Hash(stream)!=Path.GetFileName(dir))continue;
                var r=ReleaseTrust.Read(file,false);
                foreach(var asset in r.files.Values) {
                    RemoveAsset(Path.Combine(dir,asset.sha256),asset);
                    string partial=Path.Combine(dir,asset.sha256+".part");
                    ValidatePath(partial);
                    if(File.Exists(partial)&&new FileInfo(partial).Length<=asset.size)File.Delete(partial);
                }
                File.Delete(file);
                if(Directory.GetFileSystemEntries(dir).Length==0)Directory.Delete(dir);
            } catch(InvalidDataException){}
        }
    }
    static int RemoveSingle() {
        string owner=Path.Combine(home,".hyrule-single");
        ValidatePath(owner);
        if(!File.Exists(owner))return 0;
        string kind=File.ReadAllText(owner);
        if(kind!=marker&&kind!=marker+".shared")return 0;
        bool shared=kind==marker+".shared";
        bool en=English();
        var confirm=MessageBox.Show(en?
            "Close all maps first. Remove this copy's runtime and rollback files? Pre-existing data folders and the downloaded EXE are kept.\n"+Assets:
            "请先关闭所有地图窗口。移除此副本的运行文件、更新和回退文件？已有的共享资源、游戏存档及下载的 exe 会保留。\n"+Assets,
            "hyrule",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);
        if(confirm!=DialogResult.Yes)return 0;
        string prefs=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"王国之泪实时地图");
        string archive=null;
        if(Directory.Exists(prefs)) {
            var keep=MessageBox.Show(en?
                "Keep using your map preferences and records? Yes keeps them. No moves the shared profile to a dated backup and resets all map editions. Cancel stops removal.":
                "下次启动时继续使用现有地图设置和收集记录吗？\n是　保留并继续使用\n否　将所有版本共享的地图配置移到带日期的备份目录，下次重新设置\n取消　停止移除",
                "hyrule",MessageBoxButtons.YesNoCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button1);
            if(keep==DialogResult.Cancel)return 0;
            if(keep==DialogResult.No) {
                if((File.GetAttributes(prefs)&FileAttributes.ReparsePoint)!=0)throw new IOException("Invalid profile.");
                archive=prefs+"-backup-"+DateTime.Now.ToString("yyyyMMdd-HHmmss");
            }
        }
        var gate=Path.Combine(work,"install.lock");
        ValidatePath(gate);
        Directory.CreateDirectory(work);
        using(var guard=new FileStream(gate,FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
            var paths=new List<string>{active,previous};
            var history=Path.Combine(home,"Backup","history");
            ValidatePath(history);
            if(Directory.Exists(history))paths.AddRange(Directory.GetFiles(history,"v*.json"));
            var records=new Dictionary<string,Release>();
            foreach(var p in paths) {
                ValidatePath(p);
                if(!File.Exists(p))continue;
                var r=ReleaseTrust.Read(p,false);
                if(p!=active&&p!=previous&&Path.GetFileName(p)!=r.version+".json")continue;
                records[p]=r;
                var path=ProgramPath(r);
                ValidatePath(path);
                if(File.Exists(path))using(File.Open(path,FileMode.Open,FileAccess.Read,FileShare.None)){}
            }
            if(archive!=null)Directory.Move(prefs,archive);
            RemoveDownloads();
            foreach(var row in records) {
                var r=row.Value;
                foreach(var pair in r.files) {
                    var f=pair.Value;
                    if(pair.Key=="program")RemoveAsset(ProgramPath(r),f);
                    else if(!shared) {
                        RemoveAsset(Path.Combine(Assets,pair.Key),f);
                        RemoveAsset(Path.Combine(Assets,"updates",f.sha256,pair.Key),f);
                    }
                }
                File.Delete(row.Key);
            }
            foreach(var name in new[]{"result.txt","Updater.exe"}) {
                string p=Path.Combine(work,name);
                ValidatePath(p);File.Delete(p);
            }
        }
        File.Delete(gate);
        MessageBox.Show((en?"Runtime removed. Delete the downloaded EXE if you no longer need it.":
            "运行文件已移除。若不再使用，请删除下载的 hyrule.exe。")+(archive==null?"":"\n"+archive),"hyrule");
        return 0;
    }
}
