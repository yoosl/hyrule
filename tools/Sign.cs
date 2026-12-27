// Build machine only. Encrypted private key never goes into a bundle or feed.
using System;
using System.IO;
using System.Text;
using System.Security.Cryptography;
class Sign {
    static int Main(string[] args) {
        try {
            using(var rsa=new RSACryptoServiceProvider(3072,new CspParameters(24))) {
                rsa.PersistKeyInCsp=false;
                if(args.Length==3 && args[0]=="init") {
                    if(File.Exists(args[1]) || File.Exists(args[2]))throw new Exception("Signing identity exists");
                    var cipher=ProtectedData.Protect(rsa.ExportCspBlob(true),null,DataProtectionScope.CurrentUser);
                    using(var f=new FileStream(args[1],FileMode.CreateNew))f.Write(cipher,0,cipher.Length);
                    File.WriteAllText(args[2],rsa.ToXmlString(false),new UTF8Encoding(false));
                    return 0;
                }
                if(args.Length!=4 || args[0]!="sign")throw new Exception("Usage: sign key public payload");
                rsa.ImportCspBlob(ProtectedData.Unprotect(File.ReadAllBytes(args[1]),null,DataProtectionScope.CurrentUser));
                if(rsa.ToXmlString(false)!=File.ReadAllText(args[2]).Trim())throw new Exception("Key mismatch");
                Console.Write(Convert.ToBase64String(rsa.SignData(File.ReadAllBytes(args[3]),"SHA256")));
            }
            return 0;
        }catch(Exception e) { Console.Error.WriteLine(e.Message);return 1; }
    }
}
