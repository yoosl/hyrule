"""Compile the small WinForms component on the build machine only."""
import os
from pathlib import Path
import subprocess

def compile_window(root):
    source=root/'src'/'AtlasWindow.cs'
    out=root/'.build'/'AtlasWindow.dll'
    marker=root/'src/GameMarker.cs'
    trust=root/'src/ReleaseTrust.cs'
    public=root/'src/release-public.xml'
    if out.is_file() and out.stat().st_mtime_ns>=max(p.stat().st_mtime_ns for p in (source,trust,public,marker)):
        return out
    out.parent.mkdir(exist_ok=True)
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(compiler),'/nologo','/target:library','/optimize+','/codepage:65001',
                    '/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Web.Extensions.dll',
                    '/resource:'+str(public)+',ReleaseKey','/out:'+str(out),str(source),str(trust),str(marker)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    return out

if __name__=='__main__':
    print(compile_window(Path(__file__).resolve().parents[1]))
