"""Create the optional Windows worker. This script never visits a game or map cache."""
import hashlib
import importlib.metadata as meta
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = ROOT/'.build'
READER = BUILD/'landscape-study'
GIT = Path(os.environ['ProgramFiles'])/'Git/mingw64'
SOURCES = ['mc_core.cs', 'mc_index.cs', 'mc_attr.cs', 'mc_vertex.cs', 'bfres.cs']
PACKAGE = 'hyrule-3d-tools-v1.zip'
COMPILER = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'


def package(work):
    import PyInstaller.__main__
    options = ['--onedir', '--console', '--noupx', '--name', 'Landscape',
               '--distpath', str(work), '--specpath', str(work), '--workpath', str(work/'build'),
               '--log-level', 'WARN', '--paths', str(ROOT/'src'), '--paths', str(HERE)]
    for unused in ('saves', 'texture2ddecoder', 'tkinter', 'matplotlib', 'IPython', 'pytest',
                   'PyQt5', 'PySide6', 'PyQt6', 'pandas', 'torch', 'jax', 'cv2', 'numba',
                   'sklearn', 'tqdm', 'setuptools', 'notebook', 'Cython', 'webview'):
        options += ['--exclude-module', unused]
    os.environ['PYINSTALLER_CONFIG_DIR'] = str(work/'cache')
    PyInstaller.__main__.run([*options, str(HERE/'generate.py')])
    dist = work/'Landscape'
    src = [HERE/'ReadMesh.cs', *(READER/p for p in SOURCES)]
    subprocess.run([COMPILER, '/nologo', '/target:exe', '/platform:x64', '/optimize+',
                    '/unsafe', '/codepage:65001', '/out:'+str(dist/'ReadMesh.exe'), *src], check=True)
    archive = work/PACKAGE
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(dist.rglob('*')):
            if path.is_file():
                z.write(path, path.relative_to(dist))
        z.write(GIT/'bin/libzstd.dll', 'libzstd.dll')
        z.write(GIT/'share/licenses/zstd/LICENSE', 'licenses/libzstd.txt')
        z.write(Path(sys.base_prefix)/'LICENSE.txt', 'licenses/Python.txt')
        for module in ('numpy','scipy','pillow','contourpy','zstandard','pyinstaller','packaging'):
            pkg = meta.distribution(module)
            files = [p for p in pkg.files if '.dist-info/' in str(p) and 'license' in str(p).lower()]
            if not files:
                raise RuntimeError('Missing notices for '+module)
            for f in files:
                z.write(pkg.locate_file(f), 'licenses/'+str(f))
        # The MeshCodec reader is a separate GPL-2.0 executable. Include its
        # exact corresponding sources, build command and notices alongside it.
        for p in src:
            z.write(p, 'reader-source/'+p.name)
        z.write(READER/'LICENSE', 'reader-source/LICENSE-Ozibaldone.txt')
        z.write(GIT/'share/doc/xz/COPYING.GPLv2', 'reader-source/COPYING.txt')
        z.writestr('reader-source/README.txt', (
            'ReadMesh.exe - GPL-2.0. Source for this separate program is included here.\n'
            'MeshCodec: https://github.com/dt-12345/MeshCodec\n'
            'C# reader: https://github.com/Ozibaldone/TOTK-Recomp-3D-Live-Map/tree/'
            '2499eaf701dbab6101b0bd60d3f88838dc736d76/tools\n'
            'Windows .NET Framework 4 x64 build (run from this directory):\n'
            r'%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /target:exe /platform:x64 '
            '/unsafe /optimize+ /codepage:65001 /out:ReadMesh.exe ReadMesh.cs '+' '.join(SOURCES)+'\n'
            'Use the included libzstd.dll next to ReadMesh.exe.\n'))
    print(PACKAGE, archive.stat().st_size, hashlib.sha256(archive.read_bytes()).hexdigest())
    archive.replace(BUILD/PACKAGE)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=BUILD, prefix='worker-') as folder:
        package(Path(folder))
