"""Installed Windows publisher. Never execute or import files from Actions."""
import argparse, base64, datetime as dt, hashlib, json, logging, os, re
import shutil, subprocess, sys, tempfile, time, urllib.request, zipfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME))
if HOME.name=='tools':
    sys.path.insert(0,str(HOME.parent/'src'))
import binary_delta
from ci_policy import (APPROVAL, ASSEMBLY, CLOUD_FILES, DOCS, FILES, FLOW, REPO, SHA, advance, artifact_name, eligible,
                       merged, require, version, manifest_version)

ACTIVE='atlas-release.json'
LAUNCHER='hyrule.exe'
PATTERN=re.compile(r'(candidate|preview)-(v[0-9.]+)-([0-9]+)-([0-9]+)')
LOG=logging.getLogger('hyrule')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def jsonbytes(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()


def checked_metadata(meta, expected, public, base):
    for k,v in expected.items():
        require(meta[k]==v,'Unexpected build field '+k)
    version(meta['version'])
    require(meta['public']==public,'Different updater trust key')
    require(set(meta['resources'])==set(base)==set(FILES),'Resource inventory mismatch')
    for h in [*meta['resources'].values(),meta['program'],meta['launcher']]:
        require(SHA.fullmatch(h),'Invalid inventory digest')
    notes=meta['notes']
    require(isinstance(notes,list) and 1<=len(notes)<=60 and
            all(isinstance(n,str) and n.strip() and len(n.encode('utf-16-le'))<=1600
                and '\n' not in n and '\r' not in n for n in notes),'Invalid release notes')
    return {k for k in FILES if base[k]!=meta['resources'][k]}


def unpack(package, directory, expected, cfg):
    """Copy named files only, never use untrusted ZIP member paths."""
    with zipfile.ZipFile(package) as z:
        members=z.infolist()
        require(len(members)<=40 and len({e.filename.casefold() for e in members})==len(members),
                'Duplicate or unexpected ZIP entries')
        spec=z.getinfo('candidate.json')
        require(spec.file_size<131072,'Unexpected manifest length')
        meta=json.loads(z.read(spec))
        changed=checked_metadata(meta,expected,cfg['public'],cfg['resources'])
        exe='hyrule-'+manifest_version(meta['version'])+'.exe'
        names={exe,LAUNCHER,*DOCS,*('data/'+k for k in changed)}
        require({e.filename for e in members if not e.is_dir()}==names|{'candidate.json'},
                'Unexpected candidate files')
        require(sum(e.file_size for e in members)<1073741824,'Oversized artifact')
        for name in names:
            info=z.getinfo(name)
            require(0<info.file_size<=(2000000 if name in DOCS else 268435456),'File size out of bounds')
            path=directory/name
            path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src,path.open('xb') as out:
                shutil.copyfileobj(src,out)
            if name in DOCS:
                path.read_text('utf-8-sig')
            if name in (exe,LAUNCHER):
                with path.open('rb') as stream:
                    require(stream.read(2)==b'MZ','Not a Windows executable')
        require(digest(directory/exe)==meta['program'] and digest(directory/LAUNCHER)==meta['launcher'],
                'Client digest mismatch')
        log=(directory/'更新日志.md').read_text('utf8')
        require(log.splitlines()[2]=='## '+meta['version'] and
                [s[2:].strip() for s in log.split('\n## ',2)[1].splitlines() if s.startswith('- ')]==meta['notes'],
                'Changelog mismatch')
    return meta,changed


def sign(raw, directory, cfg, preview):
    # A manual preview must never be signed with the production identity.
    tool=HOME/'Sign.exe'
    require(digest(tool)==cfg['signer'] and digest(HOME/'public.xml')==cfg['public'],'Local signer changed')
    key=HOME.parent/'release.dpapi'
    public=HOME/'public.xml'
    if preview:
        key,public=directory/'test.dpapi',directory/'test.xml'
        subprocess.run([tool,'init',key,public],cwd=HOME,check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW,timeout=30)
    payload=directory/'payload.json'
    payload.write_bytes(raw)
    signature=subprocess.check_output([tool,'sign',key,public,payload],cwd=HOME,
                                      creationflags=subprocess.CREATE_NO_WINDOW,timeout=30)
    require(len(base64.b64decode(signature,validate=True))==384,'Signature length mismatch')
    return jsonbytes(dict(payload=base64.b64encode(raw).decode(),signature=signature.decode()))


def add_delta(data, dest, previous, program):
    if not previous or program.stat().st_size>binary_delta.LIMIT:
        return
    result=binary_delta.build(previous,program.read_bytes())
    if result is None:
        LOG.info('No smaller program patch available')
        return
    spec,patch=result
    data['delta']=spec
    require(binary_delta.descriptor(data)==spec,'Bad program patch metadata')
    obj=dest/(spec['sha256']+'.bin')
    with obj.open('xb') as out:
        out.write(patch)
    require(digest(obj)==spec['sha256'],'Program patch copy mismatch')
    LOG.info('Verified binary patch %d bytes, target %d bytes',len(patch),program.stat().st_size)


def manifest(source,meta,changed,issued,base):
    """Describe trusted inputs without copying the 260 MiB of shared data."""
    wire=manifest_version(meta['version'])
    inputs={'program':source/('hyrule-'+wire+'.exe')}
    for key in FILES:
        inputs[key]=(source/'data' if key in changed else base)/key
    info={}
    for key,p in inputs.items():
        h=meta['program'] if key=='program' else meta['resources'][key]
        require(digest(p)==h,'Resource mismatch '+key)
        info[key]=dict(sha256=h,size=p.stat().st_size)
    require(issued<=time.time()+600 and issued+180*86400>time.time(),'Stale build')
    data=dict(brand='hyrule',product='totk-atlas-win-x64',format=1,version=wire,
              issued=issued,expires=issued+180*86400,notes=meta['notes'],files=info)
    data['entryHashes']={k:digest(source/k) for k in (LAUNCHER,'更新日志.md','使用说明.md')}
    return data,inputs


def prepare(source,meta,changed,issued,cfg,preview,previous):
    dest=source/'handoff'
    dest.mkdir()
    data,inputs=manifest(source,meta,changed,issued,HOME/'base')
    add_delta(data,dest,previous,inputs['program'])
    signed=sign(jsonbytes(data),source,cfg,preview)
    require(len(signed)<=131072,'Update manifest too large')
    (dest/'latest.json').write_bytes(signed)
    return dest,data,inputs


def package_build(source,meta,changed,issued,cfg,preview,previous=None):
    # Retain the standalone smoke test. Production signing never builds archives.
    require(preview,'Full local packaging is only available for test signatures')
    dest,data,inputs=prepare(source,meta,changed,issued,cfg,True,previous)
    return assemble(source,meta,changed,dest,data,inputs)


def assemble(source,meta,changed,dest,data,inputs):
    from release_archives import full_zip,update_zip
    v=meta['version']
    name='hyrule-'+v
    wire=data['version']
    info=data['files']
    signed=(dest/'latest.json').read_bytes()
    for k,p in inputs.items():
        h=info[k]['sha256']
        obj=dest/(h+'.bin')
        if not obj.exists():
            shutil.copyfile(p,obj)
        require(digest(obj)==h,'Object copy mismatch')
    full=name+'.zip'
    update=name+'-update.zip'
    full_zip(dest/full,source/LAUNCHER,signed,info,inputs,{n:source/n for n in DOCS},wire)
    update_zip(dest/update,wire,signed,info,inputs,changed)
    link=f'https://github.com/{REPO}/releases/download/{v}/'
    notes=['## Windows x64','',f'- [下载完整包 {full}]({link}{full}) · 请完整解压到新文件夹，保留同级 data，双击 `hyrule.exe`。',
           '- 从同级 data 版 v1.2.6 在线升级后，已识别的原版启动器会自动精简。其他旧版可在「关于与更新」导出便携版。',
           f'- [离线增量包 {update}]({link}{update}) · 仅供导入。请在「设置 → 关于与更新 → 导入增量包」中选择原 ZIP，无需解压。',
           f'- [历史版本](https://github.com/{REPO}/releases)','',
           '已安装的客户端也可直接在线更新。latest.json 和 .bin 由客户端自动读取，无需手动下载。','', '## 本版变化','']
    if 'delta' in data:
        notes[-2:-2]=['支持差分更新的客户端会自动选择匹配的补丁。未匹配时仍可正常下载主程序。','']
    for line in meta['notes']:
        notes.append('- '+re.sub(r'[\x60<>\[\]@!\\*_#]','',line))
    notes.extend(['',f'合并记录 #{meta["pr"]}','','## SHA-256','',
                  *[f'- {k}  {digest(dest/k)}' for k in (full,update)]])
    (source/'Release.md').write_text('\n'.join(notes)+'\n','utf8',newline='\n')
    return dest


def marker(meta,artifact_id):
    return 'Hyrule assembly pending · {} · {} · {}'.format(meta['version'],meta['sha'],artifact_id)


def draft_ok(draft,meta,artifact_id):
    v=meta['version']
    require(draft and draft['draft'] and not draft['prerelease'] and draft['tag_name']==v
            and draft['target_commitish']==meta['sha'] and draft['name']=='hyrule '+v
            and draft['body'].strip()==marker(meta,artifact_id),'Release conflict')


def inventory(data,raw):
    """Expected sizes and SHA-256 of every object other than the two archives."""
    objects={f['sha256']+'.bin':(f['size'],f['sha256']) for f in data['files'].values()}
    if 'delta' in data:
        d=data['delta']
        require(binary_delta.descriptor(data)==d and d is not None,'Invalid delta')
        objects[d['sha256']+'.bin']=(d['size'],d['sha256'])
    objects['latest.json']=(len(raw),hashlib.sha256(raw).hexdigest())
    return objects


def zip_names(v):
    version(v)
    return {'hyrule-'+v+s for s in ('.zip','-update.zip')}


def validate_assets(assets,expected,unknown_archives=()):
    # During resume only the cloud runner knows the hashes of the two ZIPs.
    seen=set()
    for a in assets:
        n=a['name']
        require(n not in seen and a['state']=='uploaded' and a['size']>0
                and (n in unknown_archives or n in expected and
                     (a['size'],a['digest'])==(expected[n][0],'sha256:'+expected[n][1])),
                'Unexpected or damaged remote asset')
        seen.add(n)
    return seen


class Github:
    def __init__(self,cfg):
        self.cfg=cfg
        self.gh=HOME/'gh.exe'
        require(digest(self.gh)==cfg['gh'],'Installed GitHub CLI has changed')
        self.env=dict(os.environ,GH_NO_UPDATE_NOTIFIER='1',GH_PROMPT_DISABLED='1',GH_HOST='github.com')
        for k in ['GH_TOKEN','GITHUB_TOKEN','GH_DEBUG','GH_REPO','GH_ENTERPRISE_TOKEN','GH_CONFIG_DIR']:
            self.env.pop(k,None)
        proxy=urllib.request.getproxies().get('https')
        if proxy:
            self.env['HTTPS_PROXY']=proxy

    def call(self,*args,out=None,timeout=120):
        result=subprocess.run([self.gh,*args],cwd=HOME,env=self.env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE if out is None else out,stderr=subprocess.PIPE,
                              timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            # Do not log temporary CDN locations, credentials or repository text.
            status=re.search(rb'HTTP [0-9]{3}',result.stderr)
            reason=status[0].decode() if status else 'connection, authentication or CLI error'
            verb=' '.join(args[:2]) if args[0]=='release' else args[0]
            route=next((s.split('?')[0] for s in args if isinstance(s,str) and
                        s.startswith('repos/'+REPO+'/')), '')
            raise RuntimeError('GitHub '+verb+' '+route+' failed ('+reason+')')
        return result.stdout

    def api(self,path):
        return json.loads(self.call('api','-H','Cache-Control: no-cache','repos/'+REPO+'/'+path))

    def latest(self):
        return self.api('releases/latest')['tag_name']

    def candidates(self,latest):
        seen={}
        page=1
        while True:
            batch=self.api(f'actions/artifacts?per_page=100&page={page}')['artifacts']
            for a in batch:
                m=PATTERN.fullmatch(a['name'])
                if not m or m[1]!='candidate' or a['expired'] or version(m[2])<=version(latest):
                    continue
                run=a.get('workflow_run') or {}
                if run.get('head_branch')!='main' or run.get('id')!=int(m[3]):
                    continue
                key=(version(m[2]),int(m[3]))
                if key not in seen or a['id']>seen[key]['id']:
                    seen[key]=a
            if len(batch)<100:
                break
            page+=1
        return [seen[k] for k in sorted(seen)]

    def check_source(self,artifact,preview):
        m=PATTERN.fullmatch(artifact['name'])
        require(m and (m[1]=='preview')==preview,'Wrong artifact type')
        v,run_id,attempt=m[2],int(m[3]),int(m[4])
        run=self.api('actions/runs/'+str(run_id))
        sha=run['head_sha']
        require(eligible(dict(run,event='push')) and run['event']==('workflow_dispatch' if preview else 'push')
                and run['repository']['full_name']==REPO and run['id']==run_id
                and run['run_attempt']==attempt and run['workflow_id']==self.cfg['workflow_id'],
                'Not a successful build from the expected workflow')
        provenance=artifact['workflow_run']
        require(provenance['id']==run_id and provenance['head_sha']==sha
                and provenance['head_branch']=='main' and not artifact['expired'],'Invalid artifact origin')
        require(self.api(f'compare/{sha}...main')['status'] in ('identical','ahead'),'Build is outside main')
        flow=self.api('contents/'+FLOW+'?ref='+sha)
        require(hashlib.sha256(base64.b64decode(flow['content'])).hexdigest()==self.cfg['workflow'],
                'Workflow changed. Review before updating the locally trusted copy.')
        number=0
        if not preview:
            pulls=[p for p in self.api(f'commits/{sha}/pulls') if merged(p,sha)]
            require(len(pulls)==1,'Not a unique PR merged into main')
            number=pulls[0]['number']
            require(merged(self.api('pulls/'+str(number)),sha),'PR mismatch')
            requested=base64.b64decode(self.api('contents/VERSION?ref='+sha)['content']).decode('utf8').strip()
            require(advance(self.latest(),requested)==v,'Invalid version or an earlier release is pending')
        return dict(version=v,sha=sha,run=run_id,attempt=attempt,pr=number,preview=preview)

    def download(self,artifact,path):
        require(0<artifact['size_in_bytes']<1073741824,'Invalid artifact size')
        with path.open('xb') as out:
            self.call('api',f'repos/{REPO}/actions/artifacts/{int(artifact["id"])}/zip',out=out,timeout=600)
        require(path.stat().st_size==artifact['size_in_bytes'] and
                'sha256:'+digest(path)==artifact['digest'],'GitHub artifact digest mismatch')

    def previous_program(self,work,version_tag):
        # Only fetch the preceding public release from the pinned repository.
        # These files are inert inputs, never executed or imported. A patch
        # must reconstruct the already verified candidate byte-for-byte.
        last=self.api('releases/latest')
        tag=last['tag_name']
        require(not last['draft'] and not last['prerelease'] and version(tag)<version(version_tag),
                'Unexpected baseline release')
        assets={a['name']:a for a in last['assets']}
        if 'latest.json' not in assets:
            return None

        def fetch(asset,limit,filename):
            require(asset['state']=='uploaded' and 0<asset['size']<=limit,'Invalid baseline size')
            path=work/filename
            with path.open('xb') as out:
                self.call('api','-H','Accept: application/octet-stream',
                          f'repos/{REPO}/releases/assets/{int(asset["id"])}',out=out,timeout=300)
            require(path.stat().st_size==asset['size'] and 'sha256:'+digest(path)==asset['digest'],
                    'Baseline asset digest mismatch')
            return path.read_bytes()

        envelope=json.loads(fetch(assets['latest.json'],131072,'prior.json'))
        info=json.loads(base64.b64decode(envelope['payload'],validate=True))
        require(info['version']==manifest_version(tag) and info['product']=='totk-atlas-win-x64',
                'Incorrect baseline release')
        item=info['files']['program']
        require(SHA.fullmatch(item['sha256']),'Invalid program digest')
        asset=assets.get(item['sha256']+'.bin')
        if not asset or item['size']>binary_delta.LIMIT:
            return None
        require(asset['size']==item['size'] and asset['digest']=='sha256:'+item['sha256'],
                'Unexpected baseline program')
        cache=HOME/'last-program.bin'
        if (cache.is_file() and not cache.is_symlink() and cache.stat().st_size==item['size']
                and digest(cache)==item['sha256']):
            data=cache.read_bytes()
            require(binary_delta.sha(data)==item['sha256'],'Cached baseline changed')
            LOG.info('Reused verified baseline %s',tag)
            return data
        data=fetch(asset,binary_delta.LIMIT,'prior.bin')
        LOG.info('Verified baseline asset for %s',tag)
        return data

    def lookup(self,v):
        releases=self.api('releases?per_page=100')
        return next((r for r in releases if r['tag_name']==v),None)

    def cloud_ref(self):
        trusted=self.cfg['cloud']
        require(set(trusted)==set(CLOUD_FILES),'Incomplete local cloud policy')
        sha=self.api('git/ref/heads/main')['object']['sha']
        require(SHA.fullmatch(sha),'Invalid assembly ref')
        snapshot=self.api('git/trees/'+sha+'?recursive=1')
        blobs={b['path']:b['sha'] for b in snapshot['tree']
               if b['type']=='blob' and b['mode']=='100644'}
        require(not snapshot['truncated'] and all(trusted[k]==blobs.get(k) for k in CLOUD_FILES),
                'Cloud code changed. Review before updating local trust.')
        return sha

    def staging(self,meta,artifact_id):
        v=meta['version']
        require(version(v)>version(self.latest()),'Refusing an old or equal version')
        draft=self.lookup(v)
        if not draft:
            tags=self.api('git/matching-refs/tags/'+v)
            require(not any(t['ref']=='refs/tags/'+v for t in tags),'Tag already exists')
            self.call('release','create',v,'-R',REPO,'--target',meta['sha'],'--draft',
                      '--title','hyrule '+v,'--notes',marker(meta,artifact_id))
            for delay in (2,4,8):
                time.sleep(delay)
                draft=self.lookup(v)
                if draft:break
        draft_ok(draft,meta,artifact_id)
        return draft['id']

    def assets(self,rid):
        items=self.api('releases/'+str(rid)+'/assets?per_page=100')
        require(len(items)<100,'Too many release assets')
        return items

    def handoff(self,dest,data,meta,a,ref,baseline):
        v=meta['version']
        expected=inventory(data,(dest/'latest.json').read_bytes())
        small={'latest.json'}
        if 'delta' in data:
            small.add(data['delta']['sha256']+'.bin')
        require({p.name for p in dest.iterdir()}==small,'Unexpected local upload')
        for n in small:
            p=dest/n
            require(not p.is_symlink() and (p.stat().st_size,digest(p))==expected[n],
                    'Signing output changed')
        require(baseline==self.latest() and ref==self.cloud_ref(),'Source or baseline moved')
        rid=self.staging(meta,a['id'])
        have=validate_assets(self.assets(rid),expected,zip_names(v))
        missing=[dest/n for n in sorted(small-have)]
        if missing:
            self.call('release','upload',v,'-R',REPO,*missing,timeout=600)
            time.sleep(2)
        require(small<=validate_assets(self.assets(rid),expected,zip_names(v)),'Upload incomplete')
        draft_ok(self.api('releases/'+str(rid)),meta,a['id'])
        # A signed authorization is scoped to one draft, artifact, main commit and predecessor.
        ticket=dict(kind=APPROVAL,repo=REPO,ref=ref,baseline=baseline,draft=rid,
                    artifact=a['id'],digest=a['digest'],manifest=expected['latest.json'][1],
                    source={k:meta[k] for k in ('version','sha','run','attempt','pr','preview')},
                    workflow_id=self.cfg['workflow_id'],workflow=self.cfg['workflow'])
        approval=sign(jsonbytes(ticket),dest.parent,self.cfg,False)
        encoded=base64.b64encode(approval).decode('ascii')
        require(len(encoded)<8192,'Approval too large')
        response=self.call('api','--method','POST','-H','X-GitHub-Api-Version: 2026-03-10',
            'repos/'+REPO+'/actions/workflows/'+ASSEMBLY.split('/')[-1]+'/dispatches',
            '-f','ref=main','-f','inputs[approval]='+encoded)
        run_id=json.loads(response or b'{}').get('workflow_run_id')
        LOG.info('Delegated %s to cloud run %s: %d attachment bytes, %d approval bytes',
                 v,run_id,sum(p.stat().st_size for p in missing),len(encoded))
        self.wait_for_release(rid,v,meta['sha'],expected,run_id)

    def wait_for_release(self,rid,v,sha,expected,run_id):
        # Completion is verified against the release itself, even on older APIs returning 204.
        for _ in range(120):
            time.sleep(15)
            state=self.api('releases/'+str(rid))
            if not state['draft']:
                require(not state['prerelease'] and state['tag_name']==v and self.latest()==v
                        and self.api('commits/'+v)['sha']==sha,'Wrong published tag or Latest')
                items=self.assets(rid)
                zips=zip_names(v)
                require(validate_assets(items,expected,zips)==set(expected)|zips,'Missing release assets')
                for obj in items:
                    if obj['name'] in zips:
                        h=obj['digest'].removeprefix('sha256:')
                        require(SHA.fullmatch(h) and obj['name']+'  '+h in state['body'],
                                'Published archive digest mismatch')
                LOG.info('Confirmed cloud publication %s, %d assets',v,len(items))
                return
            if run_id:
                job=self.api('actions/runs/'+str(int(run_id)))
                require(job['status']!='completed' or job['conclusion']=='success',
                        'Assembly failed. Check the cloud run before retrying.')
        raise TimeoutError('Assembly still pending. Check the cloud run.')

    def handle(self,a,preview=False):
        expected=self.check_source(a,preview)
        if not preview:
            ref=self.cloud_ref()
            baseline=self.latest()
            require(advance(baseline,base64.b64decode(self.api(
                'contents/VERSION?ref='+expected['sha'])['content']).decode().strip())==expected['version'],
                'Invalid predecessor')
        issued=int(dt.datetime.fromisoformat(a['created_at']).timestamp())
        with tempfile.TemporaryDirectory(dir=HOME,prefix='work-') as tmp:
            work=Path(tmp)
            self.download(a,work/'download.zip')
            meta,changed=unpack(work/'download.zip',work,expected,self.cfg)
            if preview:
                package_build(work,meta,changed,issued,self.cfg,True)
                LOG.info('Checked offline preview %s',meta['version'])
                return
            previous=self.previous_program(work,meta['version'])
            dest,data,inputs=prepare(work,meta,changed,issued,self.cfg,False,previous)
            self.handoff(dest,data,meta,a,ref,baseline)
            # Keep a single inert copy only after successful delivery. Never execute this file.
            try:
                os.replace(inputs['program'],HOME/'last-program.bin')
            except OSError:
                LOG.warning('Could not cache baseline. Next release will download it.')

    def poll(self,preview=None):
        if preview:
            items=self.api(f'actions/runs/{preview}/artifacts')['artifacts']
            which=[a for a in items if a['name'].startswith('preview-') and not a['expired']]
            require(which,'No preview available')
            self.handle(max(which,key=lambda x:x['id']),True)
            return
        latest=self.latest()
        batch=self.candidates(latest)
        if not batch:
            LOG.info('No pending PR builds. Latest %s',latest)
            return
        require(json.loads(self.call('api','user'))['login']==REPO.split('/')[0],'Unexpected GitHub account')
        for a in batch:
            if version(PATTERN.fullmatch(a['name'])[2])>version(self.latest()):
                self.handle(a)


def main():
    import msvcrt
    parser=argparse.ArgumentParser()
    parser.add_argument('--preview',type=int,help='Validate a workflow_dispatch run with a throwaway key')
    args=parser.parse_args()
    require(args.preview is None or args.preview>0,'Invalid preview ID')
    LOG.setLevel(logging.INFO)
    handler=RotatingFileHandler(HOME/'publish.log',maxBytes=1000000,backupCount=3,encoding='utf8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    LOG.addHandler(handler)
    if sys.stdout is not None:
        LOG.addHandler(logging.StreamHandler(sys.stdout))
    with (HOME/'worker.lock').open('a+b') as lock:
        try:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            LOG.info('Another publisher is running')
            return
        try:
            cfg=json.loads((HOME/'config.json').read_bytes())
            Github(cfg).poll(args.preview)
        except Exception:
            LOG.exception('Stopped. No force updates. Check the next scheduled retry.')
            raise


if __name__=='__main__':
    main()
