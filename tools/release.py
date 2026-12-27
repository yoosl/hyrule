"""Build the pinned Windows launcher and sign the client data inventory offline."""
from pathlib import Path
import base64,hashlib,json,os,subprocess,tempfile,time,re

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.build'
OUT=WORK/'out'
KEY=ROOT/'.signing/release.dpapi'
PUBLIC=ROOT/'src/release-public.xml'
ENTRY='hyrule.exe'
AGENT='Updater.exe'
ACTIVE='atlas-release.json'
EXTRAS=(ENTRY,ACTIVE)

def csc(target,sources,*,public=None,define=None,console=False):
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    target.parent.mkdir(exist_ok=True,parents=True)
    args=[compiler,'/nologo','/optimize+','/codepage:65001','/target:'+('exe' if console else 'winexe'),
          '/r:System.Security.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll',
          '/out:'+str(target)]
    if public:
        args+=['/resource:'+str(public)+',ReleaseKey','/win32icon:'+str(ROOT/'data/compass.ico')]
    if define:args.append('/define:'+define)
    subprocess.run([*args,*sources],check=True,creationflags=subprocess.CREATE_NO_WINDOW)

def signer():
    path=WORK/'Sign.exe'
    csc(path,[ROOT/'tools/Sign.cs'],console=True)
    return path

def initialize():
    if KEY.exists() or PUBLIC.exists():
        raise SystemExit('已有签名材料，未覆盖。')
    KEY.parent.mkdir(exist_ok=True)
    subprocess.run([signer(),'init',KEY,PUBLIC],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    print('已生成当前 Windows 用户保护的发布密钥。')

def compile_helpers(out=OUT,public=PUBLIC):
    WORK.mkdir(exist_ok=True)
    src=[ROOT/'src/ReleaseTrust.cs',ROOT/'src/UpdateHost.cs']
    version=(ROOT/'VERSION').read_text('utf8').strip()
    if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?',version):raise ValueError('Invalid version')
    number='.'.join((version[1:].split('.')+['0','0'])[:4])
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        info=Path(tmp)/'Product.cs'
        info.write_text('using System.Reflection;\n[assembly:AssemblyProduct("hyrule")]\n'
                        '[assembly:AssemblyTitle("hyrule")]\n'
                        f'[assembly:AssemblyFileVersion("{number}")]\n'
                        f'[assembly:AssemblyInformationalVersion("{version}")]\n','utf8')
        for filename,symbol in ((ENTRY,'LAUNCHER'),(AGENT,'INSTALLER')):
            sources=[*src,info]
            if symbol=='LAUNCHER':sources.append(ROOT/'src/SingleEntry.cs')
            csc(out/filename,sources,public=public,define=symbol)

def make_payload(version,program,data,resources,notes):
    if not re.fullmatch(r'v[1-9]\d{0,2}\.(?:0|[1-9]\d{0,2})(?:\.[1-9]\d{0,2})?',version):
        raise ValueError('使用 v1.1 或 v1.1.1 的版本格式。')
    def item(p,sha):
        return dict(size=p.stat().st_size,sha256=sha)
    files={key:item(data/key,sha) for key,sha in resources.items()}
    files['program']=item(program,hashlib.sha256(program.read_bytes()).hexdigest())
    now=int(time.time())
    return dict(brand='hyrule' if program.name.startswith('hyrule-') else 'legacy',product='totk-atlas-win-x64',format=1,version=version,issued=now,
                expires=now+180*86400,notes=notes,files=files)

def signed(payload,tool,key=KEY,public=PUBLIC):
    raw=json.dumps(payload,separators=(',',':'),ensure_ascii=False,sort_keys=True).encode()
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        p=Path(tmp)/'payload'
        p.write_bytes(raw)
        signature=subprocess.check_output([tool,'sign',key,public,p],creationflags=subprocess.CREATE_NO_WINDOW)
    return json.dumps(dict(payload=base64.b64encode(raw).decode(),signature=signature.decode()),
                      separators=(',',':')).encode('ascii')

def sign_build(version,exe,resources):
    lines=(ROOT/'docs/client/更新日志.md').read_text('utf8').split('## '+version+'\n',1)[1].split('\n## ',1)[0]
    notes=[s[2:].strip() for s in lines.splitlines() if s.startswith('- ')]
    from atlas_data import manifest_version
    payload=make_payload(manifest_version(version),exe,ROOT/'data',resources,notes)
    payload['entryHashes']={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in (
        (ENTRY,OUT/ENTRY),('更新日志.md',ROOT/'docs/client/更新日志.md'),('使用说明.md',ROOT/'docs/client/使用说明.md'))}
    (OUT/ACTIVE).write_bytes(signed(payload,signer()))
    subprocess.run([OUT/ENTRY,'--verify'],check=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--init',action='store_true',required=True)
    parser.parse_args()
    initialize()
