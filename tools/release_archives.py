"""Versioned public ZIPs. The full archive has one launch target. Updates are imported."""
from pathlib import Path
import hashlib
import shutil
import tempfile
import zipfile

from single_file import pack

GUIDE='请先阅读-仅供导入.txt'
DOCS=('使用说明.md','更新日志.md','第三方许可.txt')
INSTRUCTIONS=(
    '离线增量包仅供已有客户端导入。请勿解压或运行内部文件。\r\n'
    '打开地图，在「设置 → 关于与更新 → 导入增量包」中选择原始 ZIP 文件。\r\n'
    '首次使用请下载不含 -update 的完整 ZIP，解压后双击 hyrule.exe。\r\n'
    'For import only. Choose the original ZIP in Settings → About & updates. Do not extract it.\r\n'
    'オフライン更新用です。展開せずに設定画面から ZIP を読み込んでください。\r\n'
).encode('utf-8-sig')


def write_zip(path,entries):
    # Stable timestamps and ordering make a partially uploaded release resumable.
    with zipfile.ZipFile(path,'x') as z:
        for name,item in entries.items():
            zi=zipfile.ZipInfo(name,(2024,1,1,0,0,0))
            zi.compress_type=zipfile.ZIP_STORED if name.endswith('.zip') else zipfile.ZIP_DEFLATED
            if isinstance(item,bytes):
                z.writestr(zi,item)
            else:
                with item.open('rb') as src,z.open(zi,'w') as out:
                    shutil.copyfileobj(src,out)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or z.namelist()!=list(entries):
            raise ValueError('ZIP verification failed')


def full_zip(path,launcher,raw,files,inputs,docs,version):
    if tuple(map(int,version[1:].split('.')))>=(1,2,7):
        entries={'hyrule.exe':launcher,'data/.hyrule/atlas-release.json':raw,
                 'data/.hyrule/hyrule-'+version+'.exe':inputs['program']}
        entries.update({'data/'+k:inputs[k] for k in sorted(files) if k!='program'})
        entries.update({'说明/'+k:docs[k] for k in DOCS})
        write_zip(path,entries)
        return
    with tempfile.TemporaryDirectory(dir=path.parent,prefix='full-') as tmp:
        single=Path(tmp)/'hyrule.exe'
        pack(launcher,single,raw,files,inputs)
        entries={'hyrule.exe':single}
        entries.update({'说明/'+k:docs[k] for k in DOCS})
        write_zip(path,entries)


def update_zip(path,version,raw,files,inputs,changed):
    # Existing clients resolve all paths relative to the signed manifest, one level down.
    entries={GUIDE:INSTRUCTIONS,'payload/atlas-release.json':raw,
             'payload/hyrule-'+version+'.exe':inputs['program']}
    for key in sorted(changed):
        entries['payload/data/updates/'+files[key]['sha256']+'/'+key]=inputs[key]
    write_zip(path,entries)


def signed_manifest(z):
    import struct
    from single_file import MAGIC
    with z.open('hyrule.exe') as stream:
        stream.seek(-16,2)
        length,marker=struct.unpack('<I12s',stream.read(16))
        if marker!=MAGIC or not 0<length<=131072:
            raise ValueError('Missing standalone manifest')
        stream.seek(-16-length,2)
        return stream.read(length)


def check_archive(path,version,delta,verify,launcher_hash,changed,log_hash):
    """Verify the signed payload and the pinned launcher, including each embedded resource."""
    def digest(src,size):
        h=hashlib.sha256()
        while size:
            data=src.read(min(size,1024**2))
            if not data:raise ValueError('Truncated entry')
            h.update(data)
            size-=len(data)
        return h.hexdigest()

    with zipfile.ZipFile(path) as z:
        portable=not delta and tuple(map(int,version[1:].split('.')))>=(1,2,7)
        raw=(z.read('payload/atlas-release.json') if delta else
             z.read('data/.hyrule/atlas-release.json') if portable else signed_manifest(z))
        info=verify(raw,False)
        files=info['files']
        if info['version']!=version or info.get('brand')!='hyrule':
            raise ValueError('Unexpected release')
        if portable:
            allowed={'hyrule.exe','data/.hyrule/atlas-release.json',*('说明/'+n for n in DOCS)}
            if z.getinfo('hyrule.exe').file_size>2*1024**2 or hashlib.sha256(z.read('hyrule.exe')).hexdigest()!=launcher_hash:
                raise ValueError('Launcher mismatch')
            hashes=info['entryHashes']
            if hashes['hyrule.exe']!=launcher_hash or hashes['更新日志.md']!=log_hash:
                raise ValueError('Unexpected launcher or changelog')
            for k,item in files.items():
                name='data/.hyrule/hyrule-'+version+'.exe' if k=='program' else 'data/'+k
                allowed.add(name)
                with z.open(name) as stream:
                    if digest(stream,item['size'])!=item['sha256'] or stream.read(1):
                        raise ValueError('Invalid portable object '+k)
        elif delta:
            refs={'payload/hyrule-'+version+'.exe':'program'}
            refs.update({'payload/data/updates/'+files[k]['sha256']+'/'+k:k for k in changed})
            allowed={GUIDE,'payload/atlas-release.json',*refs}
            if z.read(GUIDE)!=INSTRUCTIONS:raise ValueError('Unexpected instructions')
            for name,k in refs.items():
                with z.open(name) as f:
                    if digest(f,files[k]['size'])!=files[k]['sha256'] or f.read(1):
                        raise ValueError('Invalid update object '+k)
        else:
            allowed={'hyrule.exe',*('说明/'+n for n in DOCS)}
            stub=z.getinfo('hyrule.exe').file_size-len(raw)-16-sum(f['size'] for f in files.values())
            with z.open('hyrule.exe') as f:
                if not 0<stub<=2*1024**2 or digest(f,stub)!=launcher_hash:
                    raise ValueError('Launcher mismatch')
                for k in sorted(files):
                    if digest(f,files[k]['size'])!=files[k]['sha256']:
                        raise ValueError('Invalid embedded object '+k)
                if f.read(len(raw))!=raw or len(f.read(17))!=16:
                    raise ValueError('Manifest mismatch')
        if not delta:
            for n in DOCS:
                doc=z.read('说明/'+n)
                if not 0<len(doc)<2000000:raise ValueError('Invalid documentation')
                doc.decode('utf-8-sig')
                if portable and n in ('使用说明.md','更新日志.md') and hashlib.sha256(doc).hexdigest()!=hashes[n]:
                    raise ValueError('Portable document mismatch')
                if n=='更新日志.md' and hashlib.sha256(doc).hexdigest()!=log_hash:
                    raise ValueError('Changelog mismatch')
        if set(z.namelist())!=allowed or len(z.namelist())!=len(allowed):
            raise ValueError('Unexpected ZIP entries')
    return raw,info
