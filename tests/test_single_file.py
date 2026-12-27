"""Windows acceptance test using a signed .build/out and a disposable runtime."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/d) for d in ('src','tools','.build/deps')]
import clr
clr.AddReference(str(BASE/'.build/AtlasWindow.dll'))
from atlas_data import digest, inventory, data_folder, update_path
from single_file import pack
from update_feed import index
from updates import Updates,verify,missing,ACTIVE,program_name


def run():
    out=BASE/'.build/out'
    raw,objects=index(out)
    release=verify(raw,True)
    files=release['files']
    inputs={k:objects['objects/'+v['sha256']] for k,v in files.items()}
    with tempfile.TemporaryDirectory(prefix='hyrule-single-') as tmp:
        scratch=Path(tmp)
        download=scratch/'下载'
        download.mkdir()
        env=dict(os.environ,TEMP=tmp,TMP=tmp)
        exe=download/'hyrule.exe'
        runtime=download/'data/.hyrule'

        def invoke(arg,success=True):
            p=subprocess.run([exe,arg],cwd=scratch,env=env,timeout=150,creationflags=subprocess.CREATE_NO_WINDOW)
            assert (p.returncode==0)==success,(arg,p.returncode)
            assert list(download.glob('*.exe'))==[exe]
            assert not (scratch/'data').exists() and not (scratch/'hyrule-diagnostic').exists()

        pack(out/'hyrule.exe',exe,raw,files,inputs)
        initial=digest(exe)
        with exe.open('r+b') as data:
            data.seek((out/'hyrule.exe').stat().st_size+15)
            pos=data.tell()
            byte=data.read(1)
            data.seek(pos)
            data.write(bytes([byte[0]^1]))
        invoke('--verify',False)
        assert not (runtime/ACTIVE).exists()
        download=scratch/'single'
        download.mkdir()
        runtime=download/'data/.hyrule'
        exe=download/'hyrule.exe'
        pack(out/'hyrule.exe',exe,raw,files,inputs)
        invoke('--check')
        data=download/'data'
        assert set(download.iterdir())=={exe,data} and data_folder(runtime)==data
        assert not (runtime/'data').exists() and not (data/'data').exists()
        assert inventory(data)=={k:f['sha256'] for k,f in files.items() if k!='program'}
        assert (runtime/'Update/install.lock').is_file()
        report=json.loads((runtime/'客户端自检.json').read_bytes())
        assert report['ok'] and report['singleFile'] and report['marker']
        assert (runtime/ACTIVE).read_bytes()==raw and not missing(runtime,release)
        print('PASS tamper rejection, offline extraction, app UI and one visible EXE',flush=True)
        second=scratch/'second'
        second.mkdir()
        stamp=(runtime/program_name(release)).stat().st_mtime_ns
        mtime=(data/'hd/ground-0.zip').stat().st_mtime_ns
        (data/'items.json').unlink()
        invoke('--verify')
        assert digest(data/'items.json')==files['items.json']['sha256']
        assert (data/'hd/ground-0.zip').stat().st_mtime_ns==mtime
        assert (runtime/program_name(release)).stat().st_mtime_ns==stamp
        client=Updates(runtime,scratch/'preferences',scratch,release['version'])
        assert client.view['single'] and client.view['background']
        original=BASE/'.build/official-v1.2.6/latest.json'
        if release['version']=='v1.2.6' and original.is_file():
            client.configure('folder:'+str(original.parent),True,[],True)
            client.check()
            assert client.view['phase']=='latest' and client.plan is None
            assert (runtime/ACTIVE).read_bytes()==raw
            print('PASS original signed v1.2.6 feed leaves the portable build in place',flush=True)
        client.bundle=scratch/'bundle'
        (client.bundle/'entry').mkdir(parents=True)
        shutil.copyfile(out/'hyrule.exe',client.bundle/'entry/hyrule.exe')
        client.pick=lambda mode:second/'export.exe'
        client.export_single()
        assert digest(second/'export.exe')==initial
        first=(download,exe,runtime)
        download,exe,runtime=second,second/'export.exe',second/'data/.hyrule'
        runtime.mkdir(parents=True)
        sentinel=runtime/'unrelated.txt'
        sentinel.write_bytes(b'keep')
        invoke('--verify',False)
        assert sentinel.read_bytes()==b'keep' and not (runtime/ACTIVE).exists()
        sentinel.unlink()
        custom=second/'data/items.json'
        custom.write_bytes(b'keep')
        invoke('--verify')
        assert custom.read_bytes()==b'keep' and not missing(runtime,release)
        assert (second/'data'/update_path('items.json',files['items.json']['sha256'])).is_file()
        assert (runtime/'.hyrule-single').read_text().endswith('.shared')
        assert digest(data/'items.json')==files['items.json']['sha256']
        download,exe,runtime=first
        print('PASS repeat launch, no re-extraction, exact self-contained export',flush=True)
        prior=BASE/'发行包/hyrule-v1.2.5.zip'
        if not prior.exists() or release['version']=='v1.2.5':return
        with zipfile.ZipFile(prior) as z:
            prefix='hyrule-v1.2.5/'
            old_raw=z.read(prefix+ACTIVE)
            old=verify(old_raw,False)
            prior_exe=runtime/program_name(old)
            prior_exe.write_bytes(z.read(prefix+prior_exe.name))
        (runtime/ACTIVE).write_bytes(old_raw)
        (runtime/program_name(release)).unlink()
        feed=scratch/'feed'
        (feed/'objects').mkdir(parents=True)
        (feed/'latest.json').write_bytes(raw)
        shutil.copyfile(inputs['program'],feed/'objects'/files['program']['sha256'])
        updater=Updates(runtime,scratch/'prefs',scratch,old['version'])
        updater.configure('folder:'+str(feed),True,[],True)
        updater.startup()
        assert updater.view['phase']=='ready' and updater.plan[2]==['program']
        assert updater.view['reuse']==23 and (runtime/ACTIVE).read_bytes()==old_raw
        assert updater.view['done']==files['program']['size']
        print('PASS automatic download, 23 reused assets and no forced restart',flush=True)
        (runtime/ACTIVE).write_bytes(raw)
        history=runtime/'Backup/history'
        history.mkdir(parents=True)
        (history.parent/'previous.json').write_bytes(old_raw)
        shutil.copyfile(updater.stage(raw)/files['program']['sha256'],runtime/program_name(release))
        sentinel=runtime/'hyrule-v0.8.exe'
        sentinel.write_bytes(b'unmanaged file')
        stale=BASE/'发行包/hyrule-v1.2.2.zip'
        if stale.is_file():
            with zipfile.ZipFile(stale) as z:
                meta=z.read('hyrule-v1.2.2/atlas-release.json')
                (history/'v1.2.2.json').write_bytes(meta)
                retired=runtime/'hyrule-v1.2.2.exe'
                retired.write_bytes(z.read('hyrule-v1.2.2/'+retired.name))
            client.tidy()
            assert not retired.exists() and not (history/'v1.2.2.json').exists()
            assert prior_exe.exists() and sentinel.read_bytes()==b'unmanaged file'
            assert not updater.stage(raw).exists()
            print('PASS selective cleanup keeps rollback and unmanaged files',flush=True)


if __name__=='__main__':
    run()
