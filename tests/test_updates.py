"""Local simulation on a disposable v1.0 K12 copy. Never runs an unsigned download."""
import contextlib,hashlib,json,shutil,subprocess,sys,tempfile,threading,time,zipfile
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'tools'),str(BASE/'.build/deps')]
import release,update_feed
from atlas_data import digest,inventory
from updates import Updates,verify,UpdateError,source_url,ACTIVE,start_installer

def valid_url_tests():
    for s in ('file:///tmp','http://example.org','https://user@host','http://127.0.0.1.example.com','https://host/a?x=1'):
        try:source_url(s)
        except ValueError:continue
        raise AssertionError(s)
    assert source_url('https://example.com/atlas/')=='https://example.com/atlas'

def seed(root):
    # The only older inventory signed by this test is the authentic archived K12 release.
    meta=json.loads((BASE/'versions/v1.0.json').read_text('utf8'))
    assert meta['revision']=='K12' and digest(BASE/meta['archive'])==meta['archive_sha256']
    root.mkdir()
    old=root/meta['entry']
    with zipfile.ZipFile(BASE/meta['archive']) as z:
        old.write_bytes(z.read(old.stem+'/'+old.name))
        for key in meta['resources']:
            p=root/'data'/key
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.read(old.stem+'/data/'+key))
    assert digest(old)==meta['sha256'] and inventory(root/'data')==meta['resources']
    payload=release.make_payload('v1.0',old,root/'data',meta['resources'],['K12 共享地图资源'])
    (root/ACTIVE).write_bytes(release.signed(payload,release.signer()))
    return meta

@contextlib.contextmanager
def simulate(root):
    seed(root)
    raw,objects=update_feed.index(release.OUT)
    server=update_feed.serve(raw,objects)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:yield 'http://127.0.0.1:'+str(server.server_port),raw,objects
    finally:
        server.shutdown()
        thread.join()
        server.server_close()

def exercise(app,win,js,wait,click,capture,scratch):
    root=scratch/'installed'
    with simulate(root) as (url,raw,objects):
        app.updates=Updates(root,app.home,release.OUT,'v1.0')
        click('#settingsButton')
        click('[data-settings=updates]')
        wait("$('updateCheck')")
        click('#editFeed')
        js("$('feedInput').value="+json.dumps(url)+";$('feedForm').requestSubmit()")
        wait("updateView.state.phase==='available'")
        assert js("updateView.state.count===1 && updateView.state.reuse===23 && !!$('updateNotes').querySelector('li')")
        capture('online-offer')
        click('#updateGo')
        wait("updateView.state.phase==='ready'")
        assert js("updateView.state.done===updateView.state.total && $('updateGo').textContent.includes('安装')")
        capture('online-ready')
        click('#updateAuto')
        wait("!updateView.state.automatic")
        saved=Updates(root,app.home,release.OUT,'v1.0')
        saved.command(dict(action='startup'))
        await_phase(saved,'idle')
        assert saved.view['source']==url
        click('#updateAuto')
        wait("updateView.state.automatic")
        click('#cleanCache')
        wait("!$('confirmClean').hidden")
        click('#doClean')
        wait("updateView.state.phase==='idle' && updateView.state.cache===0")
        click('#scanAssets')
        wait("updateView.state.phase==='healthy'")
        assert js("$('savedFeed').value===updateView.state.source && $('cleanCache').disabled")
        assert js("$('settingsPage').scrollWidth<=$('settingsPage').clientWidth")
        capture('updates-tools')
        (root/'data/land.json').write_bytes(b'[]')
        click('#scanAssets')
        wait("updateView.state.phase==='available' && $('repairZip')")
        assert js("updateView.state.damaged.join(',')==='land.json'")
        capture('updates-repair')
        click('#updateGo')
        wait("updateView.state.phase==='repaired'")
        click('#editFeed')
        js("$('feedKind').value='github:';$('feedKind').onchange()")
        capture('updates-sources')
        click('#feedCancel')
        import publish
        pkg=scratch/'delta.zip'
        base=publish.choose_base('v1.0')
        publish.write_package(pkg,base['resources'],base,release.EXTRAS)
        app.updates.pick=lambda mode:pkg
        click('#importZip')
        wait("updateView.state.phase==='available' && updateView.state.offline")
        click('#updateGo')
        wait("updateView.state.phase==='ready' && updateView.state.offline")
        click('#cleanCache')
        click('#doClean')
        wait("updateView.state.phase==='idle' && updateView.state.cache===0")
        (root/ACTIVE).write_bytes(raw)
        app.updates=Updates(root,scratch/'settings',release.OUT,publish.VERSION)
        click('#updateCheck')
        wait("updateView.state.phase==='latest'")
        capture('updates-current')
        click('#updateNotesButton')
        wait("$('dialogTitle').textContent==='更新日志'")
        click('#cancel')
        print('PASS updates UI, signed offer, one-file download, saved preferences, repair, cleanup, offline import and active version.')

def await_phase(session,phase):
    for _ in range(200):
        s=session.command({'action':'status'})
        if s['phase']==phase:return s
        if s['phase']=='error':break
        time.sleep(.1)
    raise AssertionError(s)

def invoke(root,ident):
    # The helper waits for this short-lived process, never a game process.
    parent=subprocess.Popen([sys.executable,'-I','-c','import time;time.sleep(.4)'],creationflags=subprocess.CREATE_NO_WINDOW)
    p=subprocess.run([root/'Update/Updater.exe','--apply',str(parent.pid),ident],
        cwd=root,creationflags=subprocess.CREATE_NO_WINDOW,timeout=110)
    parent.wait()
    return p.returncode,(root/'Update/result.txt').read_text('utf8')

def test():
    import clr
    clr.AddReference(str(BASE/'.build/AtlasWindow.dll'))
    valid_url_tests()
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='check-update-') as folder:
        tmp=Path(folder)
        root=tmp/'atlas'
        with simulate(root) as (url,raw,objects):
            old=(root/ACTIVE).read_bytes()
            info=verify(raw,True)
            tampered=json.loads(raw)
            first=tampered['signature'][0]
            tampered['signature']=('A' if first!='A' else 'B')+tampered['signature'][1:]
            try:verify(json.dumps(tampered).encode(),True)
            except UpdateError:pass
            else:raise AssertionError('bad signature')
            print('PASS URL allowlist and rejected changed signature')
            u=Updates(root,tmp/'prefs',release.OUT,'v1.0')
            u.command(dict(action='configure',automatic=True,source=url))
            u.command(dict(action='startup'))
            state=await_phase(u,'available')
            assert state['count']==1 and state['reuse']==23 and state['total']==info['files']['program']['size']
            key='objects/'+info['files']['program']['sha256']
            program=objects[key]
            bad=tmp/'corrupted'
            bad.write_bytes(b'\0'*state['total'])
            objects[key]=bad
            u.command(dict(action='download'))
            failed=await_phase(u,'error')
            assert '校验' in failed['message'] and not list((root/'Update').rglob('*.part'))
            assert (root/ACTIVE).read_bytes()==old
            objects[key]=program
            u.command(dict(action='check'))
            await_phase(u,'available')
            u.command(dict(action='download'))
            await_phase(u,'ready')
            print('PASS L3/L5/L11 download mismatch refused, retry verified, 23 resources reused')
            stage=u.stage(raw)
            agent=root/'Update/Updater.exe'
            source=BASE/'src/UpdateHost.cs'
            def probe(src=source):
                release.csc(agent,[BASE/'src/ReleaseTrust.cs',src],public=release.PUBLIC,define='PROBE')
            probe()
            (stage/'release.json').write_bytes(b'{}')
            code,text=invoke(root,stage.name)
            assert code==1 and '已保留' in text and (root/ACTIVE).read_bytes()==old,text
            (stage/'release.json').write_bytes(raw)
            # Simulate a changed catalog in the disposable installation, as well as the program.
            (root/'data/land.json').write_bytes(b'[]')
            u.command(dict(action='check'))
            again=await_phase(u,'available')
            assert again['count']==2 and again['reuse']==22
            u.command(dict(action='download'))
            await_phase(u,'ready')
            # The old client self-test exits normally but never acknowledges a trial launch.
            fake=tmp/'Probe.cs'
            fake.write_text(source.read_text('utf8').replace('var probe=Start(next,"--trial "+nonce',
                'var probe=Start(old,"--check"').replace('+" --check"','+""'),'utf8')
            probe(fake)
            code,text=invoke(root,stage.name)
            assert code==1 and '启动检查' in text and (root/ACTIVE).read_bytes()==old,text
            assert (root/'Backup/previous.json').read_bytes()==old
            print('PASS L9/L10 stage substitution and missing health acknowledgement keep prior version')
            probe()
            shutil.copyfile(agent,tmp/'Updater.exe')
            # Run the same handoff as the live app. The independent process waits for its caller to exit.
            handoff="""import sys
from pathlib import Path
sys.path[:0]=[str(Path('src').resolve()),str(Path('.build/deps').resolve())]
import clr
clr.AddReference(str(Path('.build/AtlasWindow.dll').resolve()))
from updates import start_installer
root=Path(sys.argv[1])
start_installer(root,root.parent,root/'王国之泪实时地图-v1.0.exe',Path(sys.argv[2]))
"""
            subprocess.run([sys.executable,'-I','-B','-X','utf8','-c',handoff,str(root),str(stage)],
                           cwd=BASE,check=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=20)
            end=time.monotonic()+90
            while time.monotonic()<end:
                if (root/ACTIVE).read_bytes()==raw:break
                time.sleep(.2)
            text=(root/'Update/result.txt').read_text('utf8')
            assert (root/ACTIVE).read_bytes()==raw,text
            # Wait for PROBE to release the scratch map before TemporaryDirectory cleanup.
            for _ in range(160):
                try:
                    with (root/'Update/install.lock').open('rb'):break
                except PermissionError:time.sleep(.2)
            assert (root/'data/land.json').read_bytes()==b'[]'
            assert digest(root/'data/updates'/info['files']['land.json']['sha256']/'land.json')==info['files']['land.json']['sha256']
            print('PASS changed catalog installed in its own folder, old file preserved')
            assert (root/'Backup/previous.json').read_bytes()==old
            assert (root/'王国之泪实时地图-v1.0.exe').is_file()
            text=(root/'Update/result.txt').read_text('utf8')
            assert '升级成功' in text,text
            print('PASS independent installer, candidate WebView startup confirmation, atomic switch',text)
            shutil.copyfile(release.OUT/release.ENTRY,root/release.ENTRY)
            subprocess.run([root/release.ENTRY,'--verify'],check=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
            (root/'UpdateFeed').mkdir()
            (root/'UpdateFeed/latest.json').write_bytes(old)
            after=Updates(root,tmp/'newprefs',release.OUT,info['version'])
            after.command(dict(action='startup'))
            assert '降级' in await_phase(after,'error')['message']
            print('PASS L7/L8/L12 fixed entry verification and no version downgrade')

if __name__=='__main__':test()
