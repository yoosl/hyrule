"""Windows integration checks using a signed build and temporary folders only."""
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/d) for d in ('src','tools','.build/deps')]
import clr
clr.AddReference(str(BASE/'.build/AtlasWindow.dll'))
import publish,release
from atlas_data import digest,inventory
from release_archives import check_archive
from update_sources import ACTIVE,Package,program_name
from updates import Updates,verify,missing,UpdateError
from PyInstaller.archive.readers import CArchiveReader


def run(exe,arg):
    subprocess.run([exe,arg],cwd=exe.parent.parent,timeout=150,check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def installer(root,raw,rollback=False):
    import hashlib
    release.csc(root/'Update/Updater.exe',[BASE/'src/ReleaseTrust.cs',BASE/'src/UpdateHost.cs'],
                public=release.PUBLIC,define='PROBE')
    parent=subprocess.Popen([sys.executable,'-I','-c','import time;time.sleep(.4)'],
                            creationflags=subprocess.CREATE_NO_WINDOW)
    p=subprocess.run([root/'Update/Updater.exe','--rollback' if rollback else '--apply',str(parent.pid),
                      hashlib.sha256(raw).hexdigest()],cwd=root,creationflags=subprocess.CREATE_NO_WINDOW,timeout=110)
    parent.wait()
    print('Trial',p.returncode,(root/'Update/result.txt').read_text('utf8'),flush=True)
    assert p.returncode==0 and (root/ACTIVE).read_bytes()==raw


def bundle_files(exe,folder):
    reader=CArchiveReader(str(exe))
    for name in reader.toc:
        key=name.replace(chr(92),'/')
        if key in ('entry/hyrule.exe','更新日志.md','使用说明.md','第三方许可.txt'):
            path=folder/key
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(reader.extract(name))


def check(temp,full,delta):
    app=temp/'新安装'
    with zipfile.ZipFile(full) as z:
        assert z.testzip() is None
        assert {p.split('/')[0] for p in z.namelist()}=={'hyrule.exe','data','说明'}
        z.extractall(app)
    root=app/'data/.hyrule'
    raw=(root/ACTIVE).read_bytes()
    current=verify(raw,True)
    assert digest(app/'hyrule.exe')==current['entryHashes']['hyrule.exe']
    assert (app/'hyrule.exe').stat().st_size<2*1024**2
    run(app/'hyrule.exe','--check')
    report=json.loads((root/'客户端自检.json').read_bytes())
    assert report['ok'] and report['portable'] and report['updates'][0]==current['version']
    print('Bundled client native map symbols:', report.get('nativeIcons', 0), flush=True)
    assert not missing(root,current)
    assert {p.name for p in app.iterdir()}=={'hyrule.exe','data','说明'}
    footprint=sum(p.stat().st_size for p in app.rglob('*') if p.is_file())
    print('PASS portable UI, bytes of launcher, install, ZIP and delta:',(app/'hyrule.exe').stat().st_size,
          footprint,full.stat().st_size,delta.stat().st_size,flush=True)
    bundle=temp/'bundle'
    bundle_files(root/program_name(current),bundle)
    client=Updates(root,temp/'test-user',bundle,current['version'])
    client.tidy()
    assert client.view['storage']['maps']>100000000 and not client.view['canRollback']
    from unittest.mock import patch
    from types import SimpleNamespace
    with patch('updates.shutil.disk_usage',return_value=SimpleNamespace(free=0)):
        try:client.preflight(1024)
        except UpdateError:pass
        else:raise AssertionError('Low space must block a download')
    client.scan()
    assert client.view['phase']=='healthy'
    for package,key in [(full,'hd/sky-1.zip'),(BASE/'发行包/hyrule-v1.2.6.zip','land.json')]:
        if not package.is_file():continue
        (app/'data'/key).write_bytes(b'corrupt')
        client.scan(Package(package))
        assert client.plan[2]==[key]
        client.download()
        assert not missing(root,current)
        print('PASS offline repair',package.name,key,flush=True)
    export=temp/'导出'
    export.mkdir()
    client.pick=lambda mode:export
    client.export_portable()
    run(export/'hyrule.exe','--verify')
    assert inventory(export/'data')==report['resources']
    assert not (export/'data/.hyrule/Update').exists()
    try:client.export_portable()
    except UpdateError:pass
    else:raise AssertionError('Must refuse occupied target')
    print('PASS clean portable export and no overwrite',flush=True)
    old_zip=BASE/'发行包/hyrule-v1.2.6.zip'
    if not old_zip.is_file() or current['version'] not in ('v1.2.7','v1.2.9','v1.3','v1.3.1','v1.3.2','v1.3.3','v1.3.4'):return
    legacy=temp/'旧版'
    with zipfile.ZipFile(old_zip) as z:z.extractall(legacy)
    run(legacy/'hyrule.exe','--verify')
    runtime=legacy/'data/.hyrule'
    old=(runtime/ACTIVE).read_bytes()
    previous=verify(old,False)
    old_app=Updates(runtime,temp/'profile',temp,previous['version'])
    old_app.check(Package(delta))
    assert old_app.plan[2]==['program'] and old_app.view['reuse']==23
    old_app.download()
    assert old_app.view['phase']=='ready'
    installer(runtime,raw)
    assert (runtime/'Backup/previous.json').read_bytes()==old
    fresh=Updates(runtime,temp/'profile',bundle,current['version'])
    fresh.tidy()
    assert fresh.view['canRollback'] and fresh.view['previous']==previous['version']
    assert digest(legacy/'hyrule.exe')==digest(app/'hyrule.exe')
    assert digest(legacy/'说明/使用说明.md')==digest(app/'说明/使用说明.md')
    assert digest(legacy/'说明/更新日志.md')==digest(app/'说明/更新日志.md')
    assert not missing(runtime,previous) and not missing(runtime,current)
    assert not fresh.stage(raw).exists()
    custom=legacy/'说明/使用说明.md'
    custom.write_bytes(b'custom')
    fresh.tidy()
    assert custom.read_bytes()==b'custom'
    print('PASS v1.2.6 migration, rollback files, launcher & guide refresh, custom guide preserved',flush=True)
    old_program=runtime/program_name(previous)
    held=temp/'held.exe'
    old_program.rename(held)
    with patch.object(sys,'frozen',True,create=True):
        try:fresh.rollback(previous['version'])
        except UpdateError as e:assert '上一版本不完整' in str(e)
        else:raise AssertionError('Incomplete rollback was accepted')
    assert (runtime/ACTIVE).read_bytes()==raw
    held.rename(old_program)
    installer(runtime,old,True)
    run(legacy/'hyrule.exe','--verify')
    assert (runtime/'Backup/previous.json').read_bytes()==raw and not missing(runtime,previous)
    print('PASS rollback trial, verified previous version boots',flush=True)


def main():
    stage=BASE/'.build/portable-test'
    stage.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=stage) as t:
        temp=Path(t)
        if len(sys.argv)==3:
            full,delta=[Path(k).resolve() for k in sys.argv[1:]]
        else:
            resources=inventory(BASE/'data')
            full=temp/'full.zip'
            delta=temp/'delta.zip'
            base=publish.choose_base('v1.0')
            publish.write_package(full,resources,extras=release.EXTRAS)
            changed=publish.write_package(delta,resources,base,release.EXTRAS)
            for p in (full,delta):
                raw,info=check_archive(p,publish.WIRE,p==delta,verify,digest(release.OUT/'hyrule.exe'),
                                       changed,digest(BASE/'docs/client/更新日志.md'))
                assert raw==(release.OUT/ACTIVE).read_bytes()
        check(temp,full,delta)


if __name__=='__main__':
    main()
