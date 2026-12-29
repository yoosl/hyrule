"""Produce an unpublished Windows x64 build. Publishing is a separate step."""
import sys,os,re,json,tempfile,argparse
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--unsigned',action='store_true',help='Build a candidate for the offline signer')
args=parser.parse_args()
ROOT=Path(__file__).resolve().parent.parent
WORK=ROOT/'.build'
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'src')]
from atlas_data import document,inventory,manifest_version
from compile_window import compile_window
from release import compile_helpers,sign_build
compile_helpers()
window_dll=compile_window(ROOT)
DEPS=WORK/'deps'
version=(ROOT/'VERSION').read_text('utf8').strip()
if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?',version):
    raise SystemExit("VERSION 的格式应为 v0.1 或 v0.1.1")
parts=[int(x) for x in version[1:].split('.')]
number=tuple(parts+[0]*(4-len(parts)))
if max(number)>65535:
    raise SystemExit('版本号超出 Windows 支持范围。')
name='hyrule-'+manifest_version(version)
WORK.mkdir(exist_ok=True)
resource=WORK/'version_info.txt'
resource.write_text(f"""# UTF-8
VSVersionInfo(
 ffi=FixedFileInfo(filevers={number}, prodvers={number}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)),
 kids=[StringFileInfo([StringTable('080404B0',[
   StringStruct('ProductName','hyrule'),
   StringStruct('ProductVersion','{version}'),
   StringStruct('FileDescription','hyrule {version}'),
   StringStruct('FileVersion','{version}'),
   StringStruct('InternalName','hyrule'),
   StringStruct('OriginalFilename','{name}.exe')])]),
   VarFileInfo([VarStruct('Translation',[2052,1200])])])
""",encoding='utf8')
sys.path.insert(0,str(DEPS))
os.environ['PYTHONPATH']=str(DEPS)
os.environ['PYINSTALLER_CONFIG_DIR']=str(WORK/'cache')
import PyInstaller.__main__
options=['--noconfirm','--windowed','--onefile','--noupx','--name',name,
         '--icon',str(ROOT/'data/compass.ico'),'--log-level','WARN',
         '--version-file',str(resource),
         '--distpath',str(WORK/'out'),
         '--paths',str(DEPS),'--paths',str(ROOT/'tools/landscape'),'--paths',str(ROOT/'src')]
for mod in ('webview.platforms.edgechromium','webview.platforms.winforms','clr','pythonnet','clr_loader'):
    options+=['--hidden-import',mod]
for mod in ('webview','pythonnet','clr_loader'):
    options+=['--collect-binaries',mod]
options+=['--collect-data','webview']
for excluded in ('matplotlib','tkinter','numpy','IPython','PIL','PyQt5','PySide6','gi','pytest','PyQt6','cefpython3'):
    options+=['--exclude-module',excluded]
options+=['--add-data',str(ROOT/'src/web')+os.pathsep+'src/web']
options+=['--add-data',str(ROOT/'data/compass.ico')+os.pathsep+'data']
options+=['--add-data',str(WORK/'out/Updater.exe')+os.pathsep+'.']
options+=['--add-data',str(WORK/'out/hyrule.exe')+os.pathsep+'entry']
options+=['--add-data',str(window_dll)+os.pathsep+'src']
for doc in ('VERSION','更新日志.md','使用说明.md'):
    options+=['--add-data',str(document(ROOT,doc))+os.pathsep+'.']
options+=['--add-data',str(ROOT/'src/LICENSE_PURAH_PAD.txt')+os.pathsep+'src']
with tempfile.TemporaryDirectory(dir=WORK,prefix='bundle-') as tmp:
    from publish import licenses
    notice=Path(tmp)/'第三方许可.txt'
    notice.write_bytes(licenses())
    options+=['--add-data',str(notice)+os.pathsep+'.']
    index=Path(tmp)/'resources.json'
    resources=inventory(ROOT/'data')
    index.write_text(json.dumps(resources,sort_keys=True),'utf8')
    options+=['--add-data',str(index)+os.pathsep+'.','--specpath',tmp,'--workpath',str(Path(tmp)/'work')]
    PyInstaller.__main__.run([*options,str(ROOT/'src/client.py')])
if not args.unsigned:
    sign_build(version,WORK/'out'/(name+'.exe'),resources)
print(WORK/'out'/(name+'.exe'))
