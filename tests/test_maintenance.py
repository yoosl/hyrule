"""L13–L17. Disposable copies, authentic release archives, loopback HTTP only."""
import os,sys,threading,time,zipfile,tempfile,shutil,json
from pathlib import Path
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/x) for x in ('tests','src','tools','.build/deps')]
from test_updates import await_phase
import update_feed,update_sources,updates,publish,release
from updates import Updates,ACTIVE,verify,exclusive,UpdateError
from atlas_data import FILES,digest,resolve_files
from update_sources import source_url,address,ranged,Direct

def catalog(ver):
    entry=json.loads((BASE/'versions'/(ver+'.json')).read_text('utf8'))
    path=BASE/entry['archive']
    assert digest(path)==entry['archive_sha256']
    return path,entry

def setup(tmp):
    root=tmp/'map'
    root.mkdir()
    base,meta=catalog('v1.0')
    old,prev=catalog('v1.1')
    with zipfile.ZipFile(base) as z:
        for key in FILES:
            p=root/'data'/key
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.read(Path(meta['entry']).stem+'/data/'+key))
    with zipfile.ZipFile(old) as z:
        for key in (ACTIVE,prev['entry']):
            (root/key).write_bytes(z.read(key))
    assert verify((root/ACTIVE).read_bytes(),False)['version']=='v1.1'
    return root,base

def run(u,action,phase):
    u.command(dict(action=action))
    return await_phase(u,phase)

def test(tmp):
    root,full=setup(tmp)
    old=(root/ACTIVE).read_bytes()
    raw,objects=update_feed.index(release.OUT)
    item=verify(raw,True)['files']['program']
    sha=item['sha256']
    key='objects/'+sha
    opts=(root,tmp/'prefs',release.OUT,'v1.1')
    u=Updates(*opts)
    folder=tmp/'site'
    update_feed.export(raw,objects,folder,'v1.0')
    update_feed.export(raw,objects,tmp/'github','v1.0',github=True)
    gh=source_url('github:demo/atlas.git')
    assert address(gh,key)=='https://github.com/demo/atlas/releases/latest/download/'+sha+'.bin'
    assert digest(tmp/'github'/(sha+'.bin'))==sha and (tmp/'github/latest.json').read_bytes()==raw
    req=update_sources.Request(address(gh,key),headers={'Range':'bytes=65536-'})
    redirected=Direct(True).redirect_request(req,None,302,'',{},'https://release-assets.githubusercontent.com/example')
    assert redirected.get_header('Range')=='bytes=65536-'
    for link in ('https://bad.example/content','http://github.com/file'):
        assert Direct(True).redirect_request(req,None,302,'',{},link) is None
    assert Direct(False).redirect_request(req,None,302,'',{},'https://github.com/example') is None
    for url in ['github:a/..','github:/a/../b','github:user','folder:foo','http://host','https://a:0']:
        try:source_url(url)
        except ValueError:continue
        raise AssertionError(url)
    u.command(dict(action='configure',source=gh,automatic=False))
    u.pick=lambda mode:folder
    assert run(u,'folder','available')['count']==1
    u=Updates(*opts)
    assert u.view['sources']==['folder:'+str(folder),gh]
    u.command(dict(action='forget'))
    assert u.view['sources']==[gh] and u.view['source']==''
    print('PASS L17 saved sources, local feed, GitHub attachment layout and address validation')
    with update_feed.serve(raw,objects) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            url='http://127.0.0.1:'+str(server.server_port)
            u.command(dict(action='configure',source=url,automatic=True))
            assert run(u,'startup','available')['reuse']==23
            gate=threading.Event()
            partial=threading.Event()
            def wait_one(*args):
                res,start=ranged(*args)
                original=res.read
                def throttled(size):
                    chunk=original(size)
                    if not partial.is_set():
                        partial.set()
                        gate.wait(6)
                    return chunk
                res.read=throttled
                return res,start
            with patch.object(updates,'ranged',wait_one):
                u.command(dict(action='download'))
                assert partial.wait(5)
                assert u.command(dict(action='clean'))['phase']=='downloading'
                u.command(dict(action='pause'))
                gate.set()
                assert await_phase(u,'paused')['cache']==65536
            stage=u.stage(raw)
            part=stage/(sha+'.part')
            assert part.stat().st_size==65536
            u=Updates(*opts)
            assert run(u,'startup','available')['done']==65536
            probe=[]
            def observed(*args):
                res,start=ranged(*args)
                probe.append((res.status,start,res.headers['Content-Length']))
                return res,start
            with patch.object(updates,'ranged',observed):
                assert run(u,'download','ready')['cache']==item['size']
            assert probe==[(206,65536,str(item['size']-65536))] and digest(stage/sha)==sha
            response,start=ranged(root,url,item,item['size'])
            with response:assert start==0 and response.status==200
            # Emulate a connection ending before the signed size, then a host without Range support.
            run(u,'clean','idle')
            run(u,'check','available')
            prefix=tmp/'prefix'
            with objects[key].open('rb') as stream:prefix.write_bytes(stream.read(123456))
            original=objects[key]
            objects[key]=prefix
            assert run(u,'download','paused')['done']==123456
            objects[key]=original
            get=update_sources.open_feed
            def ignore_range(root,url,part,offset=0):
                assert offset==123456
                return get(root,url,part)
            with patch.object(update_sources,'open_feed',ignore_range):
                run(u,'download','ready')
            assert digest(stage/sha)==sha
            print('PASS L13 pause, restart, HTTP 206 exact offset, interrupted body, HTTP 200 and 416 restart')
            sentinel=stage/'keep.txt'
            sentinel.write_text('keep')
            with exclusive(root):assert '窗口' in run(u,'clean','error')['message']
            assert run(u,'clean','idle')['removed']==item['size']
            assert sentinel.read_text()=='keep' and not (stage/sha).exists()
            for p in (part,stage/'release.json'):
                p.write_bytes(raw if p.name=='release.json' else b'x')
                age=time.time()-8*86400
                os.utime(p,(age,age))
            u=Updates(*opts)
            assert run(u,'startup','available')['removed']==1 and not part.exists()
            print('PASS L15 cleanup lock, manual and automatic cleanup, unknown file preserved')
            data=root/'data'
            (data/'land.json').write_bytes(b'[]')
            (data/'hd/sky-1.zip').unlink()
            assert set(run(u,'scan','available')['damaged'])=={'land.json','hd/sky-1.zip'}
            run(u,'download','repaired')
            assert (data/'land.json').read_bytes()==b'[]'
            assert len(resolve_files(data,publish.choose_base('v1.0')['resources']))==23
            run(u,'scan','healthy')
            print('PASS L14 missing tile pack and corrupted data repaired while preserving originals')
        finally:
            server.shutdown()
            thread.join()

    u.command(dict(action='configure',source='',automatic=False))
    u.pick=lambda kind:full
    (root/'data/items.json').write_bytes(b'broken')
    assert run(u,'scan','available')['needsSource']
    assert run(u,'repairZip','available')['offline']
    run(u,'download','repaired')
    pack=tmp/'delta.zip'
    base=publish.choose_base('v1.0')
    publish.write_package(pack,base['resources'],base,release.EXTRAS)
    u.pick=lambda kind:pack
    assert run(u,'zip','available')['offline']
    assert run(u,'download','ready')['done']==item['size']
    assert (root/ACTIVE).read_bytes()==old and digest(u.stage(raw)/sha)==sha
    run(u,'clean','idle')
    bad=tmp/'bad.zip'
    with zipfile.ZipFile(bad,'w') as z:z.writestr(ACTIVE,b'{}')
    u.pick=lambda kind:bad
    assert '签名' in run(u,'zip','error')['message']
    with zipfile.ZipFile(bad,'a') as z:z.writestr('../escape','x')
    assert '路径' in run(u,'zip','error')['message']
    with zipfile.ZipFile(bad,'w') as z:
        z.writestr(ACTIVE,raw)
        z.writestr(publish.exe.name,b'0'*item['size'])
    run(u,'zip','available')
    assert '校验' in run(u,'download','error')['message']
    assert not (tmp/'escape').exists() and (root/ACTIVE).read_bytes()==old
    print('PASS L14/L16 trusted full ZIP repair, v1.1 to '+publish.VERSION+' offline staging, bad signature, paths and digest refused')
    if '--recovery' in sys.argv:
        import client
        (root/ACTIVE).write_bytes(raw)
        (root/'data/workshop.json').write_bytes(b'invalid')
        backup=updates.local_backup(root)
        backup.parent.mkdir()
        shutil.copyfile(full,backup)
        passed=[]
        def check(win):
            try:
                client.wait_js(win,"document.getElementById('go')?.textContent==='开始修复'",22)
                client.wait_js(win,"Array.from(document.fonts).some(f=>f.family.includes('Hyrule Heading') && f.status==='loaded')",10)
                assert win.run_js("getComputedStyle(document.getElementById('files')).fontFamily.includes('Hyrule Heading')")
                assert win.run_js("document.getElementById('files').textContent")=='workshop.json'
                win.run_js("languageUI.use('ja')")
                assert win.run_js("document.querySelector('h1').innerText==='マップデータを修復' && document.getElementById('go').innerText==='修復を開始'")
                win.run_js("languageUI.use('zh-CN')")
                win.run_js("document.getElementById('go').click()")
                client.wait_js(win,"document.getElementById('go').textContent==='打开地图'",25)
                assert len(resolve_files(root/'data',base['resources']))==23
                passed.append(1)
            finally:win.destroy()
        client.recover(root,tmp/'recovery',check)
        assert passed
        print('PASS independent WebView recovery, local backup and verified relaunch option')

if __name__=='__main__':
    import clr
    clr.AddReference(str(BASE/'.build/AtlasWindow.dll'))
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='maintenance-') as temp:test(Path(temp))
