"""Signed incremental downloads, offline staging and repair of installed resources."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,threading,time,zipfile,msvcrt
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError,URLError
from http.client import HTTPException
from single_file import pack
from atlas_data import digest,update_path,FILES,data_folder
from update_sources import program_name,ACTIVE,OFFICIAL_FEED,MAX_META,UpdateError,Package,open_feed,ranged,source_url

# v1.2.6's portable full ZIP was revised after the original online feed shipped.
# Only recognize the exact signed original as already current. Never stage it
# over the portable build or use it to choose the installed program.
ORIGINAL_126='8ce0d7f739be3e4a0e0f32dd013cc6206d4123f2f33e71d931729e3a81b6b94a'

def number(v):
    return tuple(map(int,v[1:].split('.')))

def verify(data,fresh):
    try:
        from AtlasDesktop import ReleaseTrust
        if not 0<len(data)<=MAX_META:raise ValueError()
        item=json.loads(ReleaseTrust.Open(data.decode('ascii'),fresh))
        if set(item['files'])!={'program',*FILES}:raise ValueError()
        return item
    except Exception as err:
        if '过期' in str(err):
            raise UpdateError('更新清单已过期，请核对系统时间或联系发布者。') from None
        raise UpdateError('更新清单无效或签名不匹配，已停止更新。') from None

def safe(path,root):
    if root.is_symlink() or root.is_junction():raise UpdateError("更新目录不能是链接。")
    cur=path
    while cur!=root:
        if cur.parent==cur or cur.is_symlink() or cur.is_junction():
            raise UpdateError('更新目录包含链接，请在独立文件夹解压。')
        cur=cur.parent
    return path

def match(p,item):
    return p.is_file() and p.stat().st_size==item['size'] and digest(p)==item['sha256']

def atomic(p,raw):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as out:
        tmp=Path(out.name)
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    try:os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)

def start_installer(root,bundle,program,stage):
    active=verify((root/ACTIVE).read_bytes(),False)
    if not match(program,active['files']['program']):
        raise UpdateError('当前程序与已安装版本不一致。')
    agent=safe(root/'Update/Updater.exe',root)
    atomic(agent,(bundle/'Updater.exe').read_bytes())
    proc=subprocess.Popen([agent,'--apply',str(os.getpid()),stage.name],cwd=root,
                          env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'),
                          creationflags=subprocess.CREATE_NO_WINDOW,close_fds=True)
    time.sleep(.65)
    if proc.poll() is not None:raise UpdateError('无法启动更新助手，请检查是否已有安装任务。')

def candidates(root,release,k):
    if k=='program':
        yield safe(root/program_name(release),root)
    else:
        data=data_folder(root)
        for key in (update_path(k,release['files'][k]['sha256']),k):
            yield safe(data/key,data)

def missing(root,release,resources=False):
    return [k for k,f in release['files'].items() if (not resources or k!='program')
            and not any(match(p,f) for p in candidates(root,release,k))]

def checked_size(path):
    if not path.exists():return 0
    if not path.is_file() or path.stat().st_nlink!=1:
        raise UpdateError('缓存中发现异常文件，请检查更新目录。')
    return path.stat().st_size

@contextmanager
def exclusive(root):
    p=safe(root/'Update/install.lock',root)
    p.parent.mkdir(parents=True,exist_ok=True)
    try:
        stream=p.open('a+b')
        try:
            stream.seek(0)
            msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            stream.close()
            raise
    except OSError:
        raise UpdateError('另一个地图窗口正在处理更新，或安装目录不可写。') from None
    try:yield
    finally:stream.close()

def local_backup(root):
    return root/'发行包/王国之泪实时地图-v1.0.zip'

def read_small(path):
    with path.open('rb') as f:return f.read(MAX_META+1)

class Updates:
    def __init__(self,root,home,bundle,version,*,default_source=''):
        self.root,self.bundle,self.version=root,bundle,version
        self.pref=home/'在线更新.json'
        single=(root/'.hyrule-single').is_file()
        self.view=dict(phase='idle',automatic=True,source='',sources=[],current=version,last=0,
                       single=single,background=single,canExport=(bundle/'entry/hyrule.exe').is_file(),
                       message='可检查本地发布清单，或配置在线更新源。',result='',cache=0,removed=0)
        try:
            state=json.loads(self.pref.read_text('utf8'))
            source=source_url(state['source'],True)
            saved=list(dict.fromkeys(source_url(s,True) for s in [source]+state.get('sources',[]) if s))
            self.view.update(source=source,sources=saved,automatic=state['automatic'] is True,
                             background=state.get('background',False) is True)
        except FileNotFoundError:
            # A saved empty source is an explicit local-only choice. Only default new installs.
            if default_source and not (root/'UpdateFeed/latest.json').is_file():
                source=source_url(default_source)
                self.view.update(source=source,sources=[source],message='可检查在线更新。')
        except (OSError,ValueError,TypeError,KeyError):pass
        try:self.view['result']=(root/'Update/result.txt').read_text('utf8')[:200]
        except (OSError,ValueError):pass
        self.lock=threading.RLock()
        self.exit=self.pick=self.reopen=None
        self.plan=None
        self.stop=threading.Event()
        self.started=self.block_install=self.recovery=False
        self.archive=None

    def change(self,**fields):
        with self.lock:self.view.update(fields)

    def installed(self):
        raw=read_small(self.root/ACTIVE)
        item=verify(raw,False)
        if item['version']!=self.version:
            raise UpdateError('请从固定入口「hyrule.exe」打开当前版本。')
        return raw,item

    def run(self,fn):
        try:fn()
        except Exception as exc:
            if isinstance(exc,UpdateError):msg=str(exc)
            elif isinstance(exc,PermissionError):msg='没有读写权限，请检查地图文件夹。'
            elif (isinstance(exc,HTTPError) and exc.code==404 and self.view['source']==OFFICIAL_FEED
                  and self.view['phase']=='checking'):
                msg='暂未找到 GitHub 正式版更新清单，仍可离线使用。'
            elif isinstance(exc,HTTPError):msg='更新源返回 HTTP '+str(exc.code)+'，请检查发布目录和文件。'
            elif isinstance(exc,FileNotFoundError):msg='找不到所需文件。请选择完整的发布目录或离线包。'
            elif isinstance(exc,(zipfile.BadZipFile,RuntimeError,NotImplementedError)):msg='无法读取 ZIP，请确认文件完整且未加密。'
            elif isinstance(exc,(URLError,TimeoutError,HTTPException,ConnectionError)):
                msg='网络中断，已保留下载进度。' if self.view['phase']=='downloading' else '无法连接更新源，请稍后重试或切换更新源。'
            else:msg='操作未完成，请检查更新源、目录权限和可用空间。'
            if self.view['phase']=='downloading' and self.plan:
                try:
                    self.sweep()
                    raw,release,keys=self.plan
                    self.change(done=sum(self.offset(self.stage(raw),release['files'][k]) for k in keys))
                except (OSError,UpdateError):pass
                interrupted=isinstance(exc,(URLError,TimeoutError,HTTPException,ConnectionError)) and not isinstance(exc,HTTPError)
                if self.stop.is_set() or interrupted:
                    self.change(phase='paused',message='已暂停，稍后可以继续。' if self.stop.is_set() else msg)
                    return
            self.change(phase='error',message=msg)

    def begin(self,phase,msg,fn):
        self.stop.clear()
        self.change(phase=phase,message=msg)
        threading.Thread(target=self.run,args=(fn,),daemon=True).start()

    def configure(self,url,auto,saved,background=None):
        if background is None:background=self.view['background']
        if type(background)!=bool:raise ValueError()
        if type(auto)!=bool:raise ValueError()
        sources=list(dict.fromkeys(s for s in [url]+saved if s))[:20]
        atomic(self.pref,json.dumps(dict(automatic=auto,source=url,sources=sources,background=background)).encode())
        if url!=self.view['source']:
            self.plan=self.archive=None
            self.change(phase='idle',last=0,message='更新源已切换。')
        self.change(automatic=auto,source=url,sources=sources,background=background)

    def choose(self,action):
        path=self.pick('folder' if action=='folder' else 'zip') if self.pick else None
        if not path:
            self.change(phase='idle',message='未选择文件或目录。')
            return
        if action=='folder':
            if not path.is_dir() or not (path/'latest.json').is_file():raise UpdateError('请选择含 latest.json 的发布目录。')
            self.configure(source_url('folder:'+str(path),True),self.view['automatic'],self.view['sources'])
            if self.recovery:self.scan()
            else:self.check()
            return
        pack=Package(path)
        if action=='repairZip':
            self.scan(pack)
        else:self.check(pack)

    def command(self,msg):
        if type(msg)!=dict:raise ValueError()
        action=msg.get('action')
        with self.lock:
            phase=self.view['phase']
            busy=phase in ('checking','downloading','installing','cleaning','exporting')
            if action=='status':return dict(self.view)
            if action=='startup':
                if self.started or busy:return dict(self.view)
                self.started=True
                self.begin('checking','正在检查本地更新状态…',self.startup)
                return dict(self.view)
            if busy:
                if action in ('pause','cancel') and phase=='downloading':self.stop.set()
                return dict(self.view)
            if action=='configure':
                url=msg.get('source')
                url=source_url(url,url in self.view['sources'])
                self.configure(url,msg.get('automatic'),self.view['sources'],msg.get('background'))
            elif action=='forget':
                old=self.view['source']
                self.configure('',self.view['automatic'],[s for s in self.view['sources'] if s!=old])
            elif action=='check' and not self.recovery:
                self.begin('checking','正在验证发布清单并比较本地文件…',self.check)
            elif action in ('zip','folder','repairZip') and not (self.recovery and action=='zip'):
                self.begin('checking','请选择文件或发布目录…',lambda:self.choose(action))
            elif action=='scan':
                self.begin('checking','正在核对已安装版本的地图资源…',self.scan)
            elif action=='single' and phase not in ('available','paused','ready') and self.view['canExport'] and not self.block_install:
                self.begin('exporting','正在制作单文件版…',self.export_single)
            elif action=='clean':
                self.begin('cleaning','正在清理更新缓存…',self.clear)
            elif action=='download' and phase in ('available','paused') and self.plan:
                self.change(rate=0,index=0,file='')
                self.begin('downloading','正在处理文件…',self.download)
            elif action=='install' and phase=='ready' and self.exit and not self.block_install:
                self.begin('installing','正在保存设置并重启地图…',self.install)
            elif action=='reopen' and phase in ('healthy','repaired') and self.reopen:
                self.begin('installing','正在重新打开地图…',self.reopen)
            else:raise ValueError()
            return dict(self.view)

    def export_single(self):
        path=self.pick('single') if self.pick else None
        if not path:
            self.change(phase='idle',message='未选择文件或目录。')
            return
        if path.suffix.lower()!='.exe':path=path.with_suffix('.exe')
        if path.exists():raise UpdateError('该文件已存在，请选择空目录或其他文件名。')
        raw,release=self.installed()
        files=release['files']
        inputs={}
        for key,item in files.items():
            inputs[key]=next((p for p in candidates(self.root,release,key) if match(p,item)),None)
            if not inputs[key]:raise UpdateError('请先校验并修复地图资源。')
        pack(self.bundle/'entry/hyrule.exe',path,raw,files,inputs)
        self.change(phase='idle',message='单文件版已导出。请双击新文件启动，原目录和个人记录已保留。')

    def prune_history(self):
        # Retire only signed, exact copies superseded by both the active and rollback releases.
        folder=safe(self.root/'Backup/history',self.root)
        if not folder.is_dir():return
        current=self.installed()[1]
        previous=verify(read_small(safe(self.root/'Backup/previous.json',self.root)),False)
        if missing(self.root,current) or missing(self.root,previous):return
        floor=min(number(current['version']),number(previous['version']))
        for path in folder.glob('v*.json'):
            try:
                stale=verify(read_small(safe(path,self.root)),False)
                if path.name!=stale['version']+'.json' or number(stale['version'])>=floor:continue
                exe=safe(self.root/program_name(stale),self.root)
                if exe.exists():
                    if not match(exe,stale['files']['program']):continue
                    exe.unlink()
                for key,item in stale['files'].items():
                    if key=='program' or item in (current['files'][key],previous['files'][key]):continue
                    data=data_folder(self.root)
                    obj=safe(data/update_path(key,item['sha256']),data)
                    if match(obj,item):obj.unlink()
                path.unlink()
            except (OSError,UpdateError):continue

    def tidy(self):
        with exclusive(self.root):
            self.sweep(automatic=True)
            self.prune_history()

    def after_upgrade(self):
        def later():
            # The installer still owns the lock until its trial has returned.
            for _ in range(12):
                time.sleep(1)
                try:
                    self.tidy()
                    return
                except (UpdateError,OSError):continue
        threading.Thread(target=later,daemon=True).start()

    def startup(self):
        try:
            if not self.block_install and (self.root/'Update/stage').is_dir():
                self.tidy()
        except (OSError,UpdateError):pass
        if self.recovery:self.scan()
        elif self.view['automatic']:
            self.check()
            if self.view['background'] and self.view['phase']=='available' and self.plan and not self.block_install:
                self.change(phase='downloading',message='正在后台下载更新…',rate=0,index=0,file='')
                self.download()
        else:self.change(phase='idle',message='自动检查已关闭，可随时手动检查。')

    def stage(self,raw):
        return safe(self.root/'Update/stage'/hashlib.sha256(raw).hexdigest(),self.root)

    def sweep(self,automatic=False,clear=False):
        # A stage belongs to the updater only if its signed inventory and directory ID agree.
        parent=safe(self.root/'Update/stage',self.root)
        total=removed=0
        for folder in parent.iterdir() if parent.is_dir() else ():
            if not re.fullmatch('[0-9a-f]{64}',folder.name):continue
            try:
                meta=safe(folder/'release.json',self.root)
                raw=read_small(meta)
                if folder!=self.stage(raw):continue
                release=verify(raw,False)
                keep=self.plan and not clear and folder==self.stage(self.plan[0])
                filenames={f['sha256']+ext for f in release['files'].values() for ext in ('','.part')}
                items=[safe(p,self.root) for p in folder.iterdir() if p.name in filenames]
                last=max(p.stat().st_mtime for p in [meta,*items])
                stale=number(release['version'])<number(self.version) or time.time()-last>7*86400
                if automatic and not stale and release['version']==self.version and not any(p.suffix=='.part' for p in items):
                    stale=not items or not missing(self.root,release,True)
                for p in items:
                    length=checked_size(p)
                    if not keep and (clear or automatic and stale):
                        p.unlink()
                        removed+=length
                    else:total+=length
                if not keep and (clear or automatic and stale):
                    meta.unlink()
                    try:folder.rmdir()
                    except OSError:pass
            except (OSError,UpdateError,ValueError):continue
        self.change(cache=total,removed=removed)
        return removed

    def clear(self):
        with exclusive(self.root):
            removed=self.sweep(clear=True)
        self.plan=self.archive=None
        self.change(phase='idle',message='已清理 '+format(removed/1048576,'.2f')+' MiB 更新缓存。')


    def scan(self,pack=None):
        raw,release=self.installed()
        keys=missing(self.root,release,True)
        if not keys:
            self.plan=self.archive=None
            self.change(phase='healthy',message=f'已校验 {len(FILES)} 个地图资源，文件完整。')
            return
        if pack:
            if any(not pack.member(release,k,True) for k in keys):
                raise UpdateError('所选 ZIP 缺少所需资源。请选择完整发行包，或使用含对应资源的更新源。')
        elif local_backup(self.root).is_file():
            try:
                backup=Package(local_backup(self.root))
                if all(backup.member(release,k,True) for k in keys):pack=backup
            except (OSError,UpdateError,zipfile.BadZipFile):pass
        self.offer(raw,release,keys,pack,True)

    def check(self,pack=None):
        root=self.root
        url=self.view['source']
        _,installed=self.installed()
        local=not pack and not url and not (root/'UpdateFeed/latest.json').is_file()
        if pack:raw=pack.manifest()
        else:
            with open_feed(root,url,'latest.json') as reply:raw=reply.read(MAX_META+1)
        release=verify(raw,not local)
        ver=release['version']
        if number(ver)<number(self.version):raise UpdateError('更新源版本更旧，已拒绝降级。')
        self.change(last=int(time.time()),latest=ver,notes=release['notes'],local=local)
        if ver==self.version:
            if release['files']!=installed['files']:
                original=(ver=='v1.2.6' and hashlib.sha256(raw).hexdigest()==ORIGINAL_126
                          and all(release['files'][k]==installed['files'][k] for k in FILES))
                if not original:raise UpdateError('同版本的文件清单不一致，请下载完整包并解压到新目录。')
                self.change(notes=installed['notes'])
            if pack:return self.scan(pack)
            self.plan=self.archive=None
            self.change(phase='latest',message='本地发行清单已验证。尚未连接远程更新源。' if local else '当前已是最新版本。')
            return
        keys=missing(root,release)
        if pack and any(not pack.member(release,k) for k in keys):
            raise UpdateError('增量包缺少所需文件，请先校验并修复基础资源，或选择完整发行包。')
        self.offer(raw,release,keys,pack,False)

    def offset(self,stage,f):
        dest=safe(stage/f['sha256'],self.root)
        if checked_size(dest) and match(dest,f):return f['size']
        n=checked_size(safe(dest.with_suffix('.part'),self.root))
        return n if n<=f['size'] else 0

    def offer(self,raw,release,keys,pack,repair):
        stage=self.stage(raw)
        total=sum(release['files'][k]['size'] for k in keys)
        done=sum(self.offset(stage,release['files'][k]) for k in keys)
        self.plan=(raw,release,keys)
        self.archive=pack
        needs_source=repair and not pack and done<total and not self.view['source'] and not (self.root/'UpdateFeed/objects').is_dir()
        if repair:
            msg=f'已校验 {len(FILES)} 个地图资源，需修复 {len(keys)} 个。'
            if pack:msg+='将从 '+pack.path.name+' 读取。'
            elif needs_source:
                msg+='请选择完整 ZIP 或配置含资源的更新源。'
            else:msg+='将从当前更新源补齐。'
        else:msg='已验证离线包 '+pack.path.name+'。' if pack else '新版本可用，下载期间可以继续使用地图。'
        self.change(phase='available',repair=repair,offline=bool(pack),needsSource=needs_source,damaged=keys if repair else [],
                    latest=release['version'],notes=release['notes'],message=msg,count=len(keys),total=total,
                    done=done,rate=0,reuse=len(release['files'])-int(repair)-len(keys))

    def stream(self,release,k,offset):
        if self.archive:
            name=self.archive.member(release,k,self.view['repair'])
            if not name:raise UpdateError('离线包不完整，请重新选择。')
            fp=self.archive.open(name)
            try:
                if offset:fp.seek(offset)
                return fp,offset
            except Exception:
                fp.close()
                raise
        return ranged(self.root,self.view['source'],release['files'][k],offset)

    def fetch(self,stage,release,k,prior):
        item=release['files'][k]
        dest=safe(stage/item['sha256'],self.root)
        if checked_size(dest) and match(dest,item):return dest
        part=safe(dest.with_suffix('.part'),self.root)
        count=checked_size(part)
        if count>item['size']:count=0
        if count<item['size']:
            response,count=self.stream(release,k,count)
            start=time.monotonic()
            initial=count
            with response,part.open('ab' if count else 'wb') as out:
                while count<=item['size']:
                    if self.stop.is_set():raise InterruptedError()
                    chunk=response.read(min(65536,item['size']-count+1))
                    if not chunk:break
                    count+=len(chunk)
                    if count>item['size']:break
                    out.write(chunk)
                    self.change(done=prior+count,rate=int((count-initial)/max(.05,time.monotonic()-start)))
        if count<item['size'] and not self.archive and self.view['source'].startswith(('http:','https:','github:')):
            raise ConnectionError()
        if count!=item['size'] or not match(part,item):
            part.unlink(missing_ok=True)
            raise UpdateError('文件校验未通过，已丢弃损坏的缓存，请重新检查。')
        os.replace(part,dest)
        return dest

    def download(self):
        raw,release,keys=self.plan
        repair=self.view['repair']
        with exclusive(self.root):
            if repair:
                if self.installed()[0]!=raw:raise UpdateError('已安装版本发生变化，请重新校验。')
            else:
                self.installed()
                verify(raw,True)
            stage=self.stage(raw)
            stage.mkdir(parents=True,exist_ok=True)
            atomic(safe(stage/'release.json',self.root),raw)
            remaining=sum(release['files'][k]['size']-self.offset(stage,release['files'][k]) for k in keys)
            if shutil.disk_usage(stage).free<remaining+32*1024**2:
                raise UpdateError('更新空间不足，请清理磁盘后重试。')
            done=0
            for i,k in enumerate(keys,1):
                if self.stop.is_set():raise InterruptedError()
                self.change(index=i,file='地图主程序' if k=='program' else k)
                self.fetch(stage,release,k,done)
                done+=release['files'][k]['size']
                self.change(done=done)
            if self.stop.is_set():raise InterruptedError()
            if repair:
                # The current and rollback releases both keep their original files.
                data=data_folder(self.root)
                for k in keys:
                    item=release['files'][k]
                    dest=safe(data/update_path(k,item['sha256']),data)
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    src=safe(stage/item['sha256'],self.root)
                    if not match(src,item):raise UpdateError('资源校验未通过，请重新校验。')
                    os.replace(src,dest)
                if missing(self.root,release,True):raise UpdateError('仍有资源未通过校验，请重新检查。')
                self.plan=self.archive=None
                (stage/'release.json').unlink(missing_ok=True)
                try:stage.rmdir()
                except OSError:pass
            self.sweep()
        if repair:self.change(phase='repaired',message=f'已修复 {len(keys)} 个资源，全部校验通过。重新打开地图即可生效。')
        else:self.change(phase='ready',message='文件校验完成。安装时只会重启地图。')

    def install(self):
        raw,release,keys=self.plan
        verify(raw,True)
        stage=self.stage(raw)
        if read_small(safe(stage/'release.json',self.root))!=raw or any(
            not match(safe(stage/release['files'][k]['sha256'],self.root),release['files'][k]) for k in keys):
            raise UpdateError('待安装文件已改变，请重新检查。')
        if not getattr(sys,'frozen',False):raise UpdateError('请使用发行版安装更新。')
        start_installer(self.root,self.bundle,Path(sys.executable),stage)
        self.exit()
