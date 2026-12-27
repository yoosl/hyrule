using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace AtlasDesktop {
    public class Asset {
        public long size;
        public string sha256;
    }
    public class Release {
        public string product,version,brand;
        public int format;
        public long issued,expires;
        public string[] notes;
        public Dictionary<string,Asset> files;
        public long Number { get {return ReleaseTrust.Number(version);} }
        public string Program { get {return (brand=="hyrule"?"hyrule-":"王国之泪实时地图-")+version+".exe";} }
    }
    public static class ReleaseTrust {
        public static long Number(string v) {
            if(v==null||!Regex.IsMatch(v,@"\Av[1-9][0-9]{0,2}\.(0|[1-9][0-9]{0,2})(\.[1-9][0-9]{0,2})?\z"))
                throw new InvalidDataException("版本格式无效");
            string[] parts=v.Substring(1).Split('.');
            return Int64.Parse(parts[0])*1000000+Int64.Parse(parts[1])*1000+(parts.Length==3?Int64.Parse(parts[2]):0);
        }
        public static string Hash(Stream stream) {
            using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        public static bool Match(string path,Asset file) {
            if(!File.Exists(path)||new FileInfo(path).Length!=file.size)return false;
            using(var stream=File.OpenRead(path))return Hash(stream)==file.sha256;
        }
        public static string Open(string text,bool fresh) {
            if(text.Length>131072)throw new InvalidDataException("清单过大");
            var converter=new JavaScriptSerializer{MaxJsonLength=131072,RecursionLimit=12};
            var envelope=converter.Deserialize<Dictionary<string,string>>(text);
            var bytes=Convert.FromBase64String(envelope["payload"]);
            var signature=Convert.FromBase64String(envelope["signature"]);
            using(var input=new StreamReader(typeof(ReleaseTrust).Assembly.GetManifestResourceStream("ReleaseKey")))
            using(var rsa=new RSACryptoServiceProvider(new CspParameters(24))) {
                rsa.PersistKeyInCsp=false;
                rsa.FromXmlString(input.ReadToEnd().Trim());
                if(!rsa.VerifyData(bytes,"SHA256",signature))throw new InvalidDataException("更新签名不匹配");
            }
            string raw=new UTF8Encoding(false,true).GetString(bytes);
            var item=converter.Deserialize<Release>(raw);
            if(item.format!=1||item.product!="totk-atlas-win-x64"||Number(item.version)<1 ||
                item.notes==null||item.notes.Length>60||item.notes.Length==0)
                throw new InvalidDataException("不兼容的清单");
            foreach(var line in item.notes)if(String.IsNullOrWhiteSpace(line)||line.Length>800)throw new InvalidDataException("日志不完整");
            var now=(long)(DateTime.UtcNow-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalSeconds;
            if(fresh && (item.expires<=now||item.issued>now+600||item.expires<=item.issued||item.expires-item.issued>181*86400))
                throw new InvalidDataException("清单已过期或系统时间不正确");
            var keys=new List<string>{"program","images.zip","items.json","land.json","lookup.json","wardrobe.json","workshop.json","world.json","world_state.json"};
            foreach(var plane in new[]{"ground","sky","depths"})
                for(int i=0;i<5;i++)keys.Add("hd/"+plane+"-"+i+".zip");
            if(item.files.Count!=keys.Count)throw new InvalidDataException("资源列表不完整");
            long total=0;
            foreach(var key in keys){
                var f=item.files[key];
                if(f.size<=0||f.size>268435456||!Regex.IsMatch(f.sha256,@"\A[a-f0-9]{64}\z"))
                    throw new InvalidDataException("资源规格无效");
                total+=f.size;
            }
            if(total>1073741824)throw new InvalidDataException("资源总量超限");
            return raw;
        }
        public static Release Read(string path,bool fresh) {
            if(new FileInfo(path).Length>131072)throw new InvalidDataException("清单过大");
            return new JavaScriptSerializer().Deserialize<Release>(Open(File.ReadAllText(path),fresh));
        }
    }
}
