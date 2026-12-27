using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using AtlasDesktop;

// The installed startup link has a fixed filename. Only a signed manifest selects the program.
static partial class UpdateHost {
    static readonly string folder=AppDomain.CurrentDomain.BaseDirectory;
#if LAUNCHER
    static readonly string home=EntryHome();
#else
    // Installed from the trusted executable at Update/Updater.exe.
    static readonly string home=Directory.GetParent(folder.TrimEnd('\\')).FullName;
#endif
    static readonly string active=Path.Combine(home,"atlas-release.json");
    static readonly string previous=Path.Combine(home,"Backup","previous.json");
    static readonly string work=Path.Combine(home,"Update");
    static readonly Encoding utf=new UTF8Encoding(false);

    // A packaged entry keeps the app, manifests and updater below data/.hyrule.
    // Legacy folder installations (and their updaters) still use home/data.
    static readonly bool besideEntry=String.Equals(Path.GetFileName(home),".hyrule",StringComparison.OrdinalIgnoreCase)
        &&String.Equals(Directory.GetParent(home).Name,"data",StringComparison.OrdinalIgnoreCase);
    static readonly string Assets=besideEntry?Directory.GetParent(home).FullName:Path.Combine(home,"data");
    static void ValidatePath(string p) {
        var cur=Path.GetFullPath(p);
        var root=Path.GetFullPath(besideEntry?Assets:home).TrimEnd('\\');
        if(besideEntry&&Directory.Exists(root)&&(File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("更新路径不能使用链接");
        if(!cur.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException("更新位置无效");
        while(!String.Equals(cur,root,StringComparison.OrdinalIgnoreCase)) {
            if((Directory.Exists(cur)||File.Exists(cur)) && (File.GetAttributes(cur)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("更新路径不能使用链接");
            cur=Path.GetDirectoryName(cur);
        }
    }
    static bool English() {
        try {
            var file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"王国之泪实时地图","language.json");
            var values=new System.Web.Script.Serialization.JavaScriptSerializer()
                .Deserialize<System.Collections.Generic.Dictionary<string,string>>(File.ReadAllText(file));
            return values["language"]=="en";
        } catch { return false; }
    }
    static string ProgramPath(Release r) {
        var file=Path.Combine(home,r.Program);
        if(r.brand!="hyrule"&&!File.Exists(file))return Path.Combine(home,"hyrule-"+r.version+".exe");
        return file;
    }
    static Release Installed(string manifest) {
        ValidatePath(manifest);
        var r=ReleaseTrust.Read(manifest,false);
        var path=ProgramPath(r);
        ValidatePath(path);
        if(!ReleaseTrust.Match(path,r.files["program"]))throw new IOException("主程序缺失或校验失败");
        return r;
    }
    static Process Start(Release r,string args) {
        var p=ProgramPath(r);
        ValidatePath(p);
        if(!ReleaseTrust.Match(p,r.files["program"]))throw new IOException("程序校验失败");
        var info=new ProcessStartInfo(p,args){UseShellExecute=false,WorkingDirectory=home};
        info.EnvironmentVariables["PYINSTALLER_RESET_ENVIRONMENT"]="1";
        return Process.Start(info);
    }
    static void Atomic(string to,byte[] bytes) {
        ValidatePath(to);
        Directory.CreateDirectory(Path.GetDirectoryName(to));
        var temp=to+"."+Guid.NewGuid().ToString("N")+".tmp";
        try {
            using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write)) {
                f.Write(bytes,0,bytes.Length);f.Flush(true);
            }
            if(File.Exists(to))File.Replace(temp,to,null);else File.Move(temp,to);
        } finally { if(File.Exists(temp))File.Delete(temp); }
    }
#if LAUNCHER
    [STAThread] static int Main(string[] args) {
        bool verify=args.Length==1&&args[0]=="--verify";
        bool check=args.Length==1&&args[0]=="--check";
        try {
            if(single) {
                int handled=InitializeSingle(args,verify,check);
                if(handled>=0)return handled;
            }
            Release r;
            try { r=Installed(active); }
            catch {
                if(verify||check||!File.Exists(previous))throw;
                r=Installed(previous);
                MessageBox.Show(English()?"The active app is unavailable. Opening backup "+r.version+". Restore the current app from a full release.":"当前程序不可用，已选择备份 "+r.version+"。请重新解压完整发行包修复当前版本。","hyrule");
            }
            if(verify)return 0;
            var child=Start(r,check?"--check":"");
            if(check){child.WaitForExit();return child.ExitCode;}
            return 0;
        }catch(UnauthorizedAccessException) {
            if(!check&&!verify)MessageBox.Show(English()?"Cannot write to the app folder. Extract the full ZIP to a writable folder, then open hyrule.exe.":"无法写入程序目录。请把完整 ZIP 解压到有写入权限的文件夹，再打开 hyrule.exe。","hyrule");
            return 1;
        }catch(Exception e) {
            if(!check&&!verify&&single)MessageBox.Show(e.Message,"hyrule");
            else if(!check&&!verify)MessageBox.Show(English()?"Cannot start hyrule. Check atlas-release.json and the versioned executable.":"无法启动，请检查 atlas-release.json 和对应版本程序。\n"+e.Message,"hyrule");
            return 1;
        }
    }
#endif
    static void Prepare(string stage,Release next) {
        foreach(var kv in next.files) {
            var f=kv.Value;
            string dst;
            if(kv.Key=="program")dst=Path.Combine(home,next.Program);
            else {
                string standard=Path.Combine(Assets,kv.Key);
                ValidatePath(standard);
                if(ReleaseTrust.Match(standard,f))continue;
                dst=Path.Combine(Assets,"updates",f.sha256,kv.Key);
            }
            ValidatePath(dst);
            if(ReleaseTrust.Match(dst,f))continue;
            var src=Path.Combine(stage,f.sha256);
            ValidatePath(src);
            if(!ReleaseTrust.Match(src,f))throw new InvalidDataException("下载文件校验失败 "+kv.Key);
            if(File.Exists(dst))throw new IOException("目标位置已存在不同的文件 "+kv.Key);
            Directory.CreateDirectory(Path.GetDirectoryName(dst));
            File.Move(src,dst);
            if(!ReleaseTrust.Match(dst,f))throw new IOException("安装文件校验失败");
        }
    }
    static void Result(string s) {
        try {Atomic(Path.Combine(work,"result.txt"),utf.GetBytes(s));}catch{}
    }
    static int Apply(int pid,string id,bool rollback=false) {
        // No writes to the running client or to the base map. The only commit is replacing active.
        var old=Installed(active);
        Process parent=null;
        try {if(pid>0)parent=Process.GetProcessById(pid);}catch(ArgumentException){}
        if(parent!=null&&!parent.WaitForExit(45000)) {Result("更新取消，旧版仍在运行。");return 2;}
        string nonce=Guid.NewGuid().ToString("N");
        string ready=Path.Combine(work,nonce+".ready");
        var stage=Path.Combine(work,"stage",id);
        string nextManifest=rollback?previous:Path.Combine(stage,"release.json");
        try {
            ValidatePath(nextManifest);
            byte[] raw=File.ReadAllBytes(nextManifest);
            using(var ms=new MemoryStream(raw))if(ReleaseTrust.Hash(ms)!=id)throw new IOException("待安装清单已变化");
            // A rollback can only select the local signed backup confirmed by
            // this client. Downloaded manifests still require freshness and a higher version.
            var next=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<Release>(ReleaseTrust.Open(utf.GetString(raw),!rollback));
            if(rollback) {
                if(next.Number>=old.Number)throw new InvalidDataException("回退版本无效");
                foreach(var pair in next.files) {
                    if(pair.Key=="program")continue;
                    var a=Path.Combine(Assets,pair.Key);
                    var b=Path.Combine(Assets,"updates",pair.Value.sha256,pair.Key);
                    ValidatePath(a);ValidatePath(b);
                    if(!ReleaseTrust.Match(a,pair.Value)&&!ReleaseTrust.Match(b,pair.Value))
                        throw new InvalidDataException("备份资源不完整");
                }
            } else {
                if(next.Number<=old.Number)throw new InvalidDataException("拒绝安装旧版本");
                ValidatePath(previous);
                if(!File.Exists(previous))Atomic(previous,File.ReadAllBytes(active));
                Prepare(stage,next);
            }
            var probe=Start(next,"--trial "+nonce
#if PROBE
                +" --check"
#endif
            );
            var timer=Stopwatch.StartNew();
            while(timer.ElapsedMilliseconds<75000 && !probe.HasExited) {
                if(File.Exists(ready)&&File.ReadAllText(ready)==next.version) {
                    Thread.Sleep(350);
                    if(probe.HasExited)break;
                    if(Installed(active).Number!=old.Number)throw new IOException("当前版本已改变");
                    // Keep the last known-good rollback until the trial actually succeeds.
                    if(File.Exists(previous)) {
                        try {
                            var prior=Installed(previous);
                            if(!rollback&&prior.Number<old.Number)Atomic(Path.Combine(home,"Backup","history",prior.version+".json"),File.ReadAllBytes(previous));
                        } catch(IOException){} catch(InvalidDataException){}
                    }
                    Atomic(previous,File.ReadAllBytes(active));
                    Atomic(active,raw);
                    Result((rollback?"已回退到 "+next.version:"升级成功，已从 "+old.version+" 更新到 "+next.version)+"。");
#if PROBE
                    probe.WaitForExit(30000);
#endif
                    return 0;
                }
                Thread.Sleep(150);
            }
            throw new IOException("新版启动检查未通过");
        } catch(Exception ex) {
            Result("更新失败，已保留 "+old.version+"。"+ex.Message);
#if !PROBE
            Start(old,"");
#endif
            return 1;
        } finally {
            try {File.Delete(ready);}catch{}
        }
    }
#if !LAUNCHER
    [STAThread] static int Main(string[] args) {
        try {
            int pid;
            if(args.Length!=3||(args[0]!="--apply"&&args[0]!="--rollback")||!Int32.TryParse(args[1],out pid)||pid<1||
                !Regex.IsMatch(args[2],@"\A[a-f0-9]{64}\z"))return 2;
            ValidatePath(Path.Combine(work,"install.lock"));
            using(var gate=new FileStream(Path.Combine(work,"install.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None))
                return Apply(pid,args[2],args[0]=="--rollback");
        }catch(Exception ex){ Result("无法执行更新。"+ex.Message);return 3; }
    }
#endif
}
