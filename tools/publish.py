"""Check and package a release. Same-version revisions require a verified rollback copy."""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from release import ENTRY,ACTIVE,EXTRAS
from atlas_data import manifest_version, document, digest as sha, inventory, update_path
WORK=ROOT/'.build'
OUT=WORK/'out'
DEPS=WORK/'deps'
VERSION=(ROOT/'VERSION').read_text('utf8').strip()
if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?',VERSION):
    raise SystemExit('请检查 VERSION。')
NAME='hyrule-'+VERSION
WIRE=manifest_version(VERSION)
exe=OUT/('hyrule-'+WIRE+'.exe')
target=ROOT/exe.name
archive=ROOT/'发行包'/(NAME+'.zip')
manifest=ROOT/'versions'/(VERSION+'.json')

def licenses():
    text='hyrule '+VERSION+'\n\n'
    text+='本项目使用本地 ZGW 寻衣地图的图标和底图。远景底图来源为 yalincc/totkmap，高清底图来自本机游戏地图资源。游戏和模组素材归原作者所有，仅供个人离线使用。\n'
    text+='声之记忆点位参考 stonelantern/totk-notes，语音及字幕可选下载源为 yalincc/totkmap。语音、台词归各自权利人所有。\n'
    text+='https://github.com/stonelantern/totk-notes\nhttps://github.com/yalincc/totkmap\n'
    text+='Microsoft Edge WebView2 SDK components © Microsoft Corporation.\nhttps://www.nuget.org/packages/Microsoft.Web.WebView2/\n'
    text+='PyInstaller bootloader (special distribution exception) https://pyinstaller.org/\n'
    text+='proxy_tools 0.1.0 · MIT · Jonathan Tushman · https://github.com/jtushman/proxy_tools\n'
    def section(title,path):
        return '\n\n'+title+'\n'+'='*60+'\n'+path.read_text('utf8',errors='replace')
    text+=section('Python 3.12',Path(sys.base_prefix)/'LICENSE.txt')
    text+=section('Hyrule Heading / Noto Sans SC',ROOT/'src/web/OFL.txt')
    text+=section('Purah Pad for TotK Recomp · player layout and version check',ROOT/'src/LICENSE_PURAH_PAD.txt')
    for package in ('pywebview','pythonnet','clr_loader','cffi','bottle','typing_extensions','pycparser','packaging','setuptools','segno','texture2ddecoder','zstandard'):
        info=next(DEPS.glob(package+'-*.dist-info'))
        for file in sorted(info.rglob('LICENSE*')):
            if file.is_file():
                text+=section(info.name[:-10]+' / '+file.name,file)
    return text.encode('utf-8-sig')

def check_client():
    options={}
    if os.name=='nt':
        startup=subprocess.STARTUPINFO()
        startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow=0
        options['startupinfo']=startup
    subprocess.run([str(OUT/ENTRY),'--check'],cwd=OUT,check=True,timeout=90,**options)
    check=json.loads((OUT/'客户端自检.json').read_text('utf8'))
    if check.get('version')!=VERSION or not check.get('ok'):
        raise SystemExit('应用自检失败，请检查 .build/out/客户端自检.json。')
    resources=inventory(ROOT/'data')
    if check.get('resources')!=resources:
        raise SystemExit('程序内置清单和当前 data 不一致，请重新构建。')
    print('版本、地图、共享资源、图标和联动界面自检通过。')
    return resources

def copy_checked(src,dst):
    with src.open('rb') as inp,dst.open('xb') as out:
        shutil.copyfileobj(inp,out)
    if sha(dst)!=sha(src):
        raise RuntimeError('文件复制校验失败')

def install_revision(files,backup):
    previous=json.loads(manifest.read_text('utf8'))
    if (previous['version']!=VERSION or previous['sha256']!=sha(target)
            or previous['archive_sha256']!=sha(files[1][1])):
        raise SystemExit('现有文件与发行清单不一致，未替换。')
    backup.mkdir(exist_ok=True)
    for _,dst in files:
        saved=backup/dst.name
        if not saved.exists():
            copy_checked(dst,saved)
        elif sha(saved)!=sha(dst):
            raise SystemExit('备份目录已包含其他版本，未替换。')
    installed=[]
    try:
        for src,dst in files:
            expected=sha(src)
            os.replace(src,dst)
            installed.append(dst)
            if sha(dst)!=expected:
                raise RuntimeError('替换后校验失败')
    except BaseException:
        for dst in reversed(installed):
            rollback=files[0][0].parent/('restore-'+dst.name)
            copy_checked(backup/dst.name,rollback)
            os.replace(rollback,dst)
        raise
    print('已备份原版',backup)

def choose_base(version):
    if not version:
        return None
    if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?',version):
        raise SystemExit('请指定已发布的共享数据基础版本。')
    if tuple(map(int,version[1:].split('.')))>=tuple(map(int,VERSION[1:].split('.'))):
        raise SystemExit('增量包需要更早的基础版本。')
    info=json.loads((manifest.parent/(version+'.json')).read_text('utf8'))
    if (info.get('version')!=version or info.get('package')!='full'
            or not info.get('resources') or info.get('layout')!=1):
        raise SystemExit('基础版必须是支持共享资源的完整发行包。')
    return info


def package_paths(resources,base=None):
    """Full archives are standalone. Updates merge into the existing client directory."""
    if not base:
        return {k:'data/'+k for k in resources}
    return {k:'data/'+update_path(k,v) for k,v in resources.items()
            if base['resources'].get(k)!=v}


def write_package(tmp,resources,base=None,extras=()):
    paths=package_paths(resources,base)
    if extras and tuple(map(int,VERSION[1:].split('.')))>=(1,2,6):
        from release_archives import full_zip,update_zip
        raw=(OUT/ACTIVE).read_bytes()
        info=json.loads(base64.b64decode(json.loads(raw)['payload'],validate=True))
        files=info['files']
        if (info['version']!=WIRE or files['program']['sha256']!=sha(exe)
                or any(files[k]['sha256']!=v for k,v in resources.items())):
            raise ValueError('构建文件与发行清单不匹配。')
        inputs={'program':exe,**{k:ROOT/'data'/k for k in resources}}
        if base:
            update_zip(tmp,WIRE,raw,files,inputs,paths)
        else:
            docs={k:document(ROOT,k) for k in ('使用说明.md','更新日志.md')}
            docs['第三方许可.txt']=licenses()
            full_zip(tmp,OUT/ENTRY,raw,files,inputs,docs,WIRE)
        return paths
    folder='' if base else NAME+'/'
    docs=NAME+'-说明/' if base else folder
    with zipfile.ZipFile(tmp,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.write(exe,folder+exe.name)
        for filename in extras:z.write(OUT/filename,folder+filename)
        for doc in ('使用说明.md','更新日志.md'):
            z.write(document(ROOT,doc),docs+doc)
        z.writestr(docs+'第三方许可.txt',licenses())
        if base:
            note=(f"适用于 {base['version']} 共享资源完整版及兼容的后续版本。\n"
                  "已支持离线更新的客户端可在「设置 → 关于与更新 → 导入增量包」中选择此 ZIP。\n"
                  "手动安装时，请先退出地图，把此包内容解压到原 EXE 所在目录，合并 data 文件夹。"
                  f"保留原文件，然后启动固定入口 {ENTRY}。\n"
                  f"本次更新包含 {len(paths)} 个变化的数据文件。旧版独立 EXE 需要先安装共享资源完整版。")
            z.writestr(docs+'升级说明.txt',note.encode('utf-8-sig'))
        for key,path in paths.items():
            method=zipfile.ZIP_STORED if key.endswith('.zip') else zipfile.ZIP_DEFLATED
            z.write(ROOT/'data'/key,folder+path,compress_type=method)
    with zipfile.ZipFile(tmp) as z:
        for filename in extras:
            if z.read(folder+filename)!=(OUT/filename).read_bytes():raise RuntimeError('启动文件校验失败')
        if z.read(folder+exe.name)!=exe.read_bytes():
            raise RuntimeError('程序文件校验失败')
        for doc in ('使用说明.md','更新日志.md'):
            if z.read(docs+doc)!=document(ROOT,doc).read_bytes():
                raise RuntimeError('说明文件校验失败')
        if not z.read(docs+'第三方许可.txt') or (base and not z.read(docs+'升级说明.txt')):
            raise RuntimeError('发行说明不完整')
        for key,path in paths.items():
            with z.open(folder+path) as member:
                if hashlib.file_digest(member,'sha256').hexdigest()!=resources[key]:
                    raise RuntimeError('资源打包校验失败 '+key)
    return paths


def publish(revision=None,backup_label=None,update_from=None,with_full=False):
    if not exe.is_file():
        raise SystemExit('请先构建 '+NAME)
    base=choose_base(update_from)
    if with_full and (not base or revision or archive.exists()):
        raise SystemExit('同时生成完整包和增量包需要新版本和基础版本，且不能覆盖已有完整包。')
    dest=archive if not base else archive.with_name(NAME+'-增量-基于'+update_from+'.zip')
    if revision:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',revision) or not re.fullmatch(r'[\w-]{1,40}',backup_label or ''):
            raise SystemExit('同版本更新需要提供修订标记和备份目录名。')
        if not all(path.is_file() and not path.is_symlink() for path in (target,dest,manifest)):
            raise SystemExit('缺少原版文件，未替换。')
    elif any(path.exists() for path in (target,dest,manifest)):
        raise SystemExit('该版本已经发布。旧文件已保留。请在 VERSION 中指定新的版本号后构建。')
    if VERSION not in document(ROOT,'更新日志.md').read_text('utf8').splitlines()[2]:
        raise SystemExit('请在更新日志顶部补充本版说明。')
    resources=check_client()
    dest.parent.mkdir(exist_ok=True)
    manifest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as staging:
        tmp=Path(staging)/dest.name
        paths=write_package(tmp,resources,base,EXTRAS)
        record=dict(version=VERSION,platform='Windows x64',entry=target.name,sha256=sha(exe),
                    archive=dest.relative_to(ROOT).as_posix(),archive_sha256=sha(tmp),
                    launcher=ENTRY,bootstrap={n:sha(OUT/n) for n in EXTRAS},
                    layout=1,package='update' if base else 'full',resources=resources,
                    assets_sha256=resources['images.zip'],changelog_sha256=sha(document(ROOT,'更新日志.md')),
                    wardrobe_sha256=resources['wardrobe.json'],workshop_sha256=resources['workshop.json'],
                    world_sha256={k:resources[k] for k in ('world.json','world_state.json')},
                    hd_sha256={k[3:]:v for k,v in resources.items() if k.startswith('hd/')})
        if base:
            record.update(update_from=update_from,base_archive_sha256=base['archive_sha256'],changed=sorted(paths))
        if with_full:
            full=Path(staging)/archive.name
            write_package(full,resources,None,EXTRAS)
            record.update(full_archive=archive.relative_to(ROOT).as_posix(),full_archive_sha256=sha(full))
        if revision:
            record['revision']=revision
        info=Path(staging)/manifest.name
        info.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
        if revision:
            staged=Path(staging)/exe.name
            copy_checked(exe,staged)
            backup=dest.parent/(VERSION+'-'+backup_label)
            install_revision(((staged,target),(tmp,dest),(info,manifest)),backup)
        else:
            pairs=[(exe,target),(tmp,dest)]
            if with_full:pairs.append((full,archive))
            for src,dst in [*pairs,(info,manifest)]:
                copy_checked(src,dst)
        # Keep the new versioned client side by side. Switch the signed pointer last.
        for filename in EXTRAS:
            dst=ROOT/filename
            if dst.is_symlink():raise RuntimeError('启动路径不能使用链接。')
            temp=Path(staging)/filename
            copy_checked(OUT/filename,temp)
            os.replace(temp,dst)
    print('已发布',ROOT/ENTRY,target,dest,'随包资源文件 '+str(len(paths))+' 个',sep='\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--revision')
    parser.add_argument('--backup-label')
    parser.add_argument('--update-from',help='以指定完整版为基础，仅打包程序、说明与变动的数据')
    parser.add_argument('--with-full',action='store_true',help='同时生成独立完整包，供新版本本地归档')
    options=parser.parse_args()
    publish(options.revision,options.backup_label,options.update_from,options.with_full)
