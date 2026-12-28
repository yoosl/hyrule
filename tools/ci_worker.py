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
from ci_policy import (DOCS, FILES, FLOW, REPO, SHA, advance, artifact_name, eligible,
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


def package_build(source,meta,changed,issued,cfg,preview,previous=None):
    v=meta['version']
    name='hyrule-'+v
    wire=manifest_version(v)
    exe='hyrule-'+wire+'.exe'
    dest=source/'assets'
    dest.mkdir()
    inputs={'program':source/exe}
    for key in FILES:
        inputs[key]=(source/'data' if key in changed else HOME/'base')/key
    info={}
    for key,p in inputs.items():
        h=meta['program'] if key=='program' else meta['resources'][key]
        require(digest(p)==h,'Resource mismatch '+key)
        info[key]=dict(sha256=h,size=p.stat().st_size)
        obj=dest/(h+'.bin')
        if not obj.exists():
            shutil.copyfile(p,obj)
        require(digest(obj)==h,'Object copy mismatch')
    require(issued<=time.time()+600 and issued+180*86400>time.time(),'Stale build')
    data=dict(brand='hyrule',product='totk-atlas-win-x64',format=1,version=wire,
              issued=issued,expires=issued+180*86400,notes=meta['notes'],files=info)
    data['entryHashes']={k:digest(source/k) for k in (LAUNCHER,'更新日志.md','使用说明.md')}
    add_delta(data,dest,previous,inputs['program'])
    signed=sign(jsonbytes(data),source,cfg,preview)
    (dest/'latest.json').write_bytes(signed)
    # Use only packaging code installed alongside this worker, never code from the candidate.
    from release_archives import full_zip,update_zip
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
            raise RuntimeError('GitHub '+args[0]+': '+reason)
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
        data=fetch(asset,binary_delta.LIMIT,'prior.bin')
        LOG.info('Verified baseline asset for %s',tag)
        return data

    def lookup(self,v):
        releases=self.api('releases?per_page=100')
        return next((r for r in releases if r['tag_name']==v),None)

    def publish(self,dest,meta):
        v=meta['version']
        sha=meta['sha']
        require(version(v)>version(self.latest()),'Refusing an old or equal version')
        sums={p.name:digest(p) for p in dest.iterdir()}
        notes=dest.parent/'Release.md'
        draft=self.lookup(v)
        if not draft:
            tags=self.api('git/matching-refs/tags/'+v)
            require(not any(t['ref']=='refs/tags/'+v for t in tags),'Tag already exists')
            self.call('release','create',v,'-R',REPO,'--target',sha,'--draft',
                      '--title','hyrule '+v,'--notes-file',notes)
            for delay in (2,4,8):
                time.sleep(delay)
                draft=self.lookup(v)
                if draft:break
        require(draft and draft['draft'] and not draft['prerelease'] and draft['target_commitish']==sha
                and draft['name']=='hyrule '+v
                and draft['body'].replace('\r\n','\n').strip()==notes.read_text('utf8').strip(),
                'Release conflict. Existing releases will not be replaced.')
        path='releases/'+str(draft['id'])
        def pending():
            assets=self.api(path+'/assets?per_page=100')
            have=set()
            for item in assets:
                n=item['name']
                require(n in sums and n not in have and item['state']=='uploaded'
                        and item['size']==(dest/n).stat().st_size and item['digest']=='sha256:'+sums[n],
                        'Unexpected or damaged remote asset')
                have.add(n)
            return [dest/n for n in sums if n not in have]
        missing=pending()
        if missing:
            self.call('release','upload',v,'-R',REPO,*missing,timeout=1800)
            time.sleep(3)
        require(not pending() and self.api(path)['draft'] and version(v)>version(self.latest()),
                'Release changed before publication')
        self.call('release','edit',v,'-R',REPO,'--draft=false','--latest=true')
        time.sleep(4)
        require(not self.api(path)['draft'] and self.latest()==v and not pending(),
                'Check published release and Latest')
        LOG.info('Published %s, PR %s, %s assets',v,meta['pr'],len(sums))

    def handle(self,a,preview=False):
        expected=self.check_source(a,preview)
        issued=int(dt.datetime.fromisoformat(a['created_at']).timestamp())
        with tempfile.TemporaryDirectory(dir=HOME,prefix='work-') as tmp:
            work=Path(tmp)
            self.download(a,work/'download.zip')
            meta,changed=unpack(work/'download.zip',work,expected,self.cfg)
            previous=self.previous_program(work,meta['version']) if not preview else None
            dest=package_build(work,meta,changed,issued,self.cfg,preview,previous)
            LOG.info('Checked build %s, %s, %d assets, %d changed resources, preview=%s',
                     meta['run'],meta['version'],len(list(dest.iterdir())),len(changed),preview)
            if not preview:
                self.publish(dest,meta)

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
