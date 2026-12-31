"""Signed incremental downloads, offline staging and repair of installed resources."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile,threading,time,zipfile,msvcrt
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError,URLError
from http.client import HTTPException
from single_file import pack
import binary_delta
from atlas_data import manifest_version,digest,update_path,FILES,data_folder
from update_sources import program_name,ACTIVE,OFFICIAL_FEED,MAX_META,UpdateError,Package,open_feed,ranged,source_url

# v1.2.6's portable full ZIP was revised after the original online feed shipped.
# Only recognize the exact signed original as already current. Never stage it
# over the portable build or use it to choose the installed program.
ORIGINAL_126='8ce0d7f739be3e4a0e0f32dd013cc6206d4123f2f33e71d931729e3a81b6b94a'

PRIOR_PROGRAM='a01bb6c22f843650247830b41285a444544842011ed3164b44fdf98c9609fbb6'
ORIGINAL_PORTABLE={'hyrule.exe':'cddfce7cd4ad0e2019d199bff4c05553bd25c6c97f7af85878160f30a817dfa6',
                   '使用说明.md':'729146a800122aae22f4cb8608978f96c54bb3bcb97c4ec02d2949cbbd8c1755',
                   '更新日志.md':'fe70f99f2f2358aeb291cda414988331e4554929aa0851e0a0bd4055575592bc'}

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

def start_installer(root,bundle,program,stage,rollback=False):
    active=verify((root/ACTIVE).read_bytes(),False)
    if not match(program,active['files']['program']):
        raise UpdateError('当前程序与已安装版本不一致。')
    agent=safe(root/'Update/Updater.exe',root)
    atomic(agent,(bundle/'Updater.exe').read_bytes())
    proc=subprocess.Popen([agent,'--rollback' if rollback else '--apply',str(os.getpid()),stage.name],cwd=root,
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
        version=manifest_version(version)
        self.root,self.bundle,self.version=root,bundle,version
        self.pref=home/'在线更新.json'
        single=(root/'.hyrule-single').is_file()
        self.portable=data_folder(root)==root.parent
        self.directory=root.parent.parent if self.portable else root
        self.backup=root/'Backup/previous.json'
        self.view=dict(phase='idle',automatic=True,source='',sources=[],current=version,last=0,
                       single=single,portable=self.portable,background=single or self.portable,
                       storage=None,previous='',canRollback=False,entryNotice='',canExport=(bundle/'entry/hyrule.exe').is_file(),
                       message='可随时检查更新。',cache=0,removed=0)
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
        self.last_notice=None
        self.lock=threading.RLock()
        self.exit=self.pick=self.reopen=None
        self.plan=None
        self.delta=None
        self.stop=threading.Event()
        self.started=self.block_install=self.recovery=False
        self.archive=None

    def change(self,**fields):
        with self.lock:self.view.update(fields)

    def open_notice(self):
        # Only an actual visit to About consumes a success. Keep the installer's
        # result intact for diagnostics, including failures and rollbacks.
        if self.block_install:return ''
        try:
            with safe(self.root/'Update/result.txt',self.root).open('r',encoding='utf-8-sig') as f:
                text=f.read(200).strip()
                stamp=os.fstat(f.fileno()).st_mtime_ns
        except (OSError,ValueError,UpdateError):return ''
        match=re.fullmatch(r'(?:升级成功，已从 v[0-9.]+ 更新到 |更新成功，当前版本为 )(v[0-9.]+)。',text)
        if not match:
            # Never show an unrecognised success as a persistent error.
            if text.startswith(('升级成功','更新成功')):return ''
            target=re.match(r'(?:已回退到 |更新失败，已保留 )(v[0-9.]+)。',text)
            if target and manifest_version(target[1])!=self.version:return ''
            return text
        if manifest_version(match[1])!=self.version:return ''
        # The same version pair can be installed again after a rollback.
        key=hashlib.sha256(f'{self.root}\n{stamp}\n{text}'.encode()).hexdigest()
        if self.last_notice==key:return ''
        seen=self.pref.with_name('已读更新.json')
        try:
            history=json.loads(seen.read_text('utf8'))
            if not isinstance(history,list):history=[]
        except (OSError,ValueError):history=[]
        self.last_notice=key
        if key in history:return ''
        try:atomic(seen,json.dumps(history[-31:]+[key]).encode())
        except OSError:pass  # Still show at most once in this session.
        # A verified newer release supersedes even an unread success. Retire
        # the receipt so cancelling the new download cannot revive it.
        if self.view.get('latest',self.version)!=self.version:return ''
        return text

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
                    self.change(done=self.transfer(self.stage(raw),release,keys)[1])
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
            if action=='notice':return dict(result=self.open_notice())
            if action=='startup':
                if self.started or busy:return dict(self.view)
                self.started=True
                self.begin('checking','正在检查更新…',self.startup)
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
                self.begin('checking','正在检查更新…',self.check)
            elif action in ('zip','folder','repairZip') and not (self.recovery and action=='zip'):
                self.begin('checking','请选择文件或发布目录…',lambda:self.choose(action))
            elif action=='scan':
                self.begin('checking','正在核对已安装版本的地图资源…',self.scan)
            elif action=='rollback' and self.exit and not self.block_install and self.view['canRollback'] and msg.get('version')==self.view['previous']:
                self.begin('installing','正在校验上一版本…',lambda:self.rollback(msg['version']))
            elif action=='portable' and self.view['canExport'] and not self.block_install:
                self.begin('exporting','正在导出便携版…',self.export_portable)
            elif action=='single' and phase not in ('available','paused','ready') and self.view['canExport'] and not self.block_install:
                self.begin('exporting','正在制作单文件版…',self.export_single)
            elif action=='clean':
                self.begin('cleaning','正在清理更新缓存…',self.clear)
            elif action=='download' and phase in ('available','paused') and self.plan:
                self.change(rate=0,index=0,file='')
                message='正在修复地图资源…' if self.view['repair'] else '正在导入更新…' if self.archive else '正在下载更新…'
                self.begin('downloading',message,self.download)
            elif action=='install' and phase=='ready' and self.exit and not self.block_install:
                self.begin('installing','正在保存设置并重启地图…',self.install)
            elif action=='reopen' and phase in ('healthy','repaired') and self.reopen:
                self.begin('installing','正在重新打开地图…',self.reopen)
            else:raise ValueError()
            return dict(self.view)

    def preflight(self,required):
        # All update writes stay on the installation volume. Probe before
        # downloading, then repeat immediately before handing off to the helper.
        work=safe(self.root/'Update',self.root)
        try:
            work.mkdir(parents=True,exist_ok=True)
            for folder in {work,self.root,data_folder(self.root)}:
                if not folder.exists():continue
                if folder.is_symlink() or folder.is_junction():raise UpdateError('更新目录不能是链接。')
                with tempfile.TemporaryFile(dir=folder):pass
            free=shutil.disk_usage(work).free
        except OSError as error:
            raise UpdateError('地图目录不可写，请将整个文件夹移到有写入权限的位置。') from error
        self.change(free=free,required=required+32*1024**2)
        if free<required+32*1024**2:raise UpdateError('更新空间不足，请清理磁盘后重试。')

    def previous(self):
        if not safe(self.backup,self.root).is_file():return None
        return verify(read_small(self.backup),False)

    def measure(self):
        # Count known files only. No recursive walk through user directories.
        def size(p):
            try:return p.stat().st_size if p.is_file() and not p.is_symlink() else 0
            except OSError:return 0
        _,current=self.installed()
        try:prior=self.previous()
        except (OSError,UpdateError):prior=None
        data=data_folder(self.root)
        maps=sum(size(safe(data/k,data)) for k in FILES)
        updates=safe(data/'updates',data)
        if updates.is_dir():
            for folder in updates.iterdir():
                if not re.fullmatch('[a-f0-9]{64}',folder.name) or folder.is_junction() or folder.is_symlink():continue
                for k in FILES:maps+=size(safe(folder/k,data))
        entry=size(safe(self.directory/'hyrule.exe',self.directory))
        program=size(self.root/program_name(current))
        previous=prior['version'] if prior and number(prior['version'])<number(self.version) else ''
        backup=size(self.root/program_name(prior)) if previous else 0
        # An unconverted SFX would reapply its embedded version at next launch.
        can=bool(previous and backup and 0<entry<=2*1024**2 and not self.recovery)
        history=safe(self.root/'Backup/history',self.root)
        self.change(previous=previous,canRollback=can,history=history.is_dir() and any(history.glob('v*.json')),
                    storage=dict(maps=maps,program=program+entry,
                    backup=backup,free=shutil.disk_usage(self.root).free))

    def rollback(self,expected):
        if not getattr(sys,'frozen',False):raise UpdateError('请使用发行版安装更新。')
        self.preflight(0)
        with exclusive(self.root):
            _,current=self.installed()
            source=read_small(safe(self.backup,self.root))
            prior=verify(source,False)
            if prior['version']!=expected or number(expected)>=number(self.version) or missing(self.root,prior):
                raise UpdateError('上一版本不完整，已取消回退。')
            if not match(Path(sys.executable),current['files']['program']):
                raise UpdateError('当前程序与已安装版本不一致。')
            ident=hashlib.sha256(source).hexdigest()
        start_installer(self.root,self.bundle,Path(sys.executable),Path(ident),rollback=True)
        self.exit()

    def entry_files(self,release):
        expected=release.get('entryHashes',{})
        for name in ('hyrule.exe','使用说明.md','更新日志.md'):
            src=self.bundle/'entry'/name if name=='hyrule.exe' else self.bundle/name
            if not src.is_file() or digest(src)!=expected.get(name):
                raise UpdateError('启动器或说明文件校验失败。')
            yield name,src

    def sync_entry(self):
        if not self.portable or not self.view['canExport']:return
        _,current=self.installed()
        if not current.get('entryHashes'):return
        if not match(self.root/program_name(current),current['files']['program']):
            raise UpdateError('当前程序与已安装版本不一致。')
        prior=self.previous() or {}
        trusted=dict(prior.get('entryHashes',{}))
        # The first published portable build predated signed launcher digests.
        # Only its exact original files qualify for the one-time conversion.
        if prior.get('version')=='v1.2.6' and prior['files']['program']['sha256']==PRIOR_PROGRAM:
            trusted=ORIGINAL_PORTABLE
        launcher=safe(self.directory/'hyrule.exe',self.directory)
        if not launcher.is_file():return
        if launcher.stat().st_size>2*1024**2 and trusted is not ORIGINAL_PORTABLE:return
        for name,src in self.entry_files(current):
            dst=self.directory/name if name=='hyrule.exe' else self.directory/'说明'/name
            safe(dst,self.directory)
            if dst.exists():
                if not dst.is_file() or dst.stat().st_nlink!=1:continue
                if name!='hyrule.exe' and dst.stat().st_size>2*1024**2:continue
                present=digest(dst)
                if present==current['entryHashes'][name]:continue
                if present!=trusted.get(name):
                    if name=='hyrule.exe':self.change(entryNotice='保留了自定义启动器。可导出便携版以使用轻量启动器。')
                    continue
            elif name=='hyrule.exe':
                continue
            # Only replace a recognized target, including during an interrupted retry.
            atomic(dst,src.read_bytes())

    def export_portable(self):
        target=self.pick('portable') if self.pick else None
        if not target:
            self.change(phase='idle',message='未选择文件或目录。')
            return
        if not target.is_dir() or target.is_symlink() or target.is_junction() or any(target.iterdir()):
            raise UpdateError('请选择一个空的普通文件夹。')
        if target.resolve().is_relative_to(data_folder(self.root).resolve()):
            raise UpdateError('请在地图资源目录之外另选空文件夹。')
        raw,info=self.installed()
        if shutil.disk_usage(target).free<sum(f['size'] for f in info['files'].values())+8*1024**2:
            raise UpdateError('更新空间不足，请清理磁盘后重试。')
        with tempfile.TemporaryDirectory(dir=target,prefix='export-') as temp:
            stage=Path(temp)/'hyrule'
            runtime=stage/'data/.hyrule'
            runtime.mkdir(parents=True)
            (stage/'说明').mkdir()
            for key,item in info['files'].items():
                src=next((p for p in candidates(self.root,info,key) if match(p,item)),None)
                if src is None:raise UpdateError('请先校验并修复地图资源。')
                dest=runtime/program_name(info) if key=='program' else stage/'data'/key
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(src,dest)
                if not match(dest,item):raise UpdateError('资源校验未通过，请重新校验。')
            (runtime/ACTIVE).write_bytes(raw)
            for name,src in self.entry_files(info):
                shutil.copyfile(src,stage/name if name=='hyrule.exe' else stage/'说明'/name)
            shutil.copyfile(self.bundle/'第三方许可.txt',stage/'说明/第三方许可.txt')
            if any(p!=Path(temp) for p in target.iterdir()):raise UpdateError('请选择一个空的普通文件夹。')
            # Publish the entry last so an interrupted export cannot be started.
            for n in ('data','说明','hyrule.exe'):(stage/n).rename(target/n)
        self.change(phase='idle',message='便携版已导出，请从新文件夹打开 hyrule.exe。原目录和个人记录已保留。')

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
        if not folder.is_dir() or not any(folder.glob('v*.json')):return
        current=self.installed()[1]
        previous=self.previous()
        if not previous:return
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
                    if match(obj,item):
                        obj.unlink()
                        # Prune only empty directories along this owned asset path.
                        parent=obj.parent
                        while parent!=data/'updates':
                            try:parent.rmdir()
                            except OSError:break
                            parent=parent.parent
                path.unlink()
            except (OSError,UpdateError):continue

    def tidy(self):
        with exclusive(self.root):
            try:self.sync_entry()
            except (OSError,UpdateError):
                self.change(entryNotice='无法同步启动器或说明，保留原文件。请检查目录权限或导出便携版。')
            self.sweep(automatic=True)
            self.prune_history()
            self.measure()

    def after_upgrade(self,refresh=None):
        def later():
            # The installer still owns the lock until its trial has returned.
            for _ in range(12):
                time.sleep(1)
                try:
                    self.tidy()
                except (UpdateError,OSError):continue
                if refresh:
                    try:refresh()
                    except Exception:pass  # The window may have closed during cleanup.
                return
        threading.Thread(target=later,daemon=True).start()

    def startup(self):
        try:
            if not self.block_install and (self.root/ACTIVE).is_file() and data_folder(self.root).is_relative_to(self.directory):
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
                patch=binary_delta.descriptor(release)
                if patch:
                    filenames.update(patch['sha256']+ext for ext in ('','.part'))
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
            self.prune_history()
            self.measure()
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
            self.change(phase='latest',message='当前仅检查本地更新。' if local else '当前已是最新版本。')
            return
        keys=missing(root,release)
        if pack and any(not pack.member(release,k) for k in keys):
            raise UpdateError('更新包缺少所需文件，请先修复地图资源或选择完整包。')
        self.offer(raw,release,keys,pack,False)

    def offset(self,stage,f):
        dest=safe(stage/f['sha256'],self.root)
        if checked_size(dest) and match(dest,f):return f['size']
        n=checked_size(safe(dest.with_suffix('.part'),self.root))
        return n if n<=f['size'] else 0

    def transfer(self,stage,release,keys):
        # Progress counts transferred bytes. The installer still receives the
        # original complete signed files, even when a patch is much smaller.
        total=done=0
        for key in keys:
            item=release['files'][key]
            if key=='program' and self.delta:
                total+=self.delta['size']
                if match(safe(stage/item['sha256'],self.root),item):
                    done+=self.delta['size']
                else:done+=self.offset(stage,self.delta)
            else:
                total+=item['size']
                done+=self.offset(stage,item)
        return total,done

    def choose_delta(self,stage,release,remaining):
        spec=binary_delta.descriptor(release)
        if not spec:return None
        old=self.installed()[1]
        item=old['files']['program']
        if spec['base']!=item['sha256'] or item['size']>binary_delta.LIMIT:return None
        target=release['files']['program']
        prior=self.offset(stage,target)
        if prior==target['size']:return None
        needed=spec['size']-self.offset(stage,spec)
        # Prefer an almost complete full download. Keep enough space for
        # both the downloaded patch and the atomically reconstructed target.
        if needed>=target['size']-prior or self.view['free']<remaining+prior+needed+32*1024**2:
            return None
        if not match(safe(self.root/program_name(old),self.root),item):return None
        return spec

    def offer(self,raw,release,keys,pack,repair):
        stage=self.stage(raw)
        self.delta=None
        total,done=self.transfer(stage,release,keys)
        self.preflight(total-done)
        saved=0
        if not repair and not pack and 'program' in keys:
            self.delta=self.choose_delta(stage,release,total-done)
            if self.delta:
                full_remaining=total-done
                total,done=self.transfer(stage,release,keys)
                saved=full_remaining-(total-done)
                self.change(required=total-done+release['files']['program']['size']+32*1024**2)
        self.plan=(raw,release,keys)
        self.archive=pack
        needs_source=repair and not pack and done<total and not self.view['source'] and not (self.root/'UpdateFeed/objects').is_dir()
        if repair:
            msg=f'已校验 {len(FILES)} 个地图资源，需修复 {len(keys)} 个。'
            if pack:msg+='将从 '+pack.path.name+' 读取。'
            elif needs_source:
                msg+='请选择完整 ZIP 或配置含资源的更新源。'
            else:msg+='将从当前更新源补齐。'
        else:msg='已选择更新包，可以开始导入。' if pack else '发现新版本，下载时可以继续使用地图。'
        self.change(phase='available',repair=repair,offline=bool(pack),needsSource=needs_source,damaged=keys if repair else [],
                    delta=bool(self.delta),savedBytes=saved,fallback=False,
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

    def patch_program(self,stage,release,prior):
        spec=self.delta
        target=release['files']['program']
        dest=safe(stage/target['sha256'],self.root)
        if checked_size(dest) and match(dest,target):return
        old=self.installed()[1]
        source=safe(self.root/program_name(old),self.root)
        try:
            if old['files']['program']['sha256']!=spec['base'] or not match(source,old['files']['program']):
                raise ValueError('Base changed')
            path=self.fetch(stage,{'files':{'patch':spec}},'patch',prior)
            if self.stop.is_set():raise InterruptedError()
            self.change(rate=0)
            with source.open('rb') as a,path.open('rb') as b:
                result=binary_delta.apply(a.read(binary_delta.LIMIT+1),b.read(spec['size']+1),
                                          spec,target,self.stop.is_set)
            if self.stop.is_set():raise InterruptedError()
            atomic(dest,result)
            if not match(dest,target):raise ValueError('Staged program mismatch')
        except (OSError,ValueError,UpdateError,HTTPException,MemoryError):
            if self.stop.is_set():raise InterruptedError()
            self.delta=None
            total,done=self.transfer(stage,release,self.plan[2])
            self.change(total=total,done=done,rate=0,file='地图主程序',delta=False,
                        fallback=True,savedBytes=0,message='正在下载更新…')
            self.preflight(total-done)
            self.fetch(stage,release,'program',prior)
        finally:
            # Never discard a paused patch. Only touch objects named by the
            # signed manifest, and never change the running executable.
            if not self.stop.is_set():
                for ext in ('','.part'):
                    p=safe(stage/(spec['sha256']+ext),self.root)
                    if p.exists():
                        checked_size(p)
                        p.unlink()
        if self.delta:
            part=safe(dest.with_suffix('.part'),self.root)
            if part.exists():
                checked_size(part)
                part.unlink()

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
            total,done=self.transfer(stage,release,keys)
            self.preflight(total-done+(release['files']['program']['size'] if self.delta else 0))
            done=0
            for i,k in enumerate(keys,1):
                if self.stop.is_set():raise InterruptedError()
                self.change(index=i,file='地图主程序' if k=='program' else k)
                if k=='program' and self.delta:
                    self.patch_program(stage,release,done)
                else:self.fetch(stage,release,k,done)
                done+=(self.delta if k=='program' and self.delta else release['files'][k])['size']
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
        self.measure()
        if repair:self.change(phase='repaired',message=f'已修复 {len(keys)} 个资源，全部校验通过。重新打开地图即可生效。')
        else:self.change(phase='ready',message='更新已就绪。安装时只会重启地图。')

    def install(self):
        raw,release,keys=self.plan
        verify(raw,True)
        stage=self.stage(raw)
        if read_small(safe(stage/'release.json',self.root))!=raw or any(
            not match(safe(stage/release['files'][k]['sha256'],self.root),release['files'][k]) for k in keys):
            raise UpdateError('待安装文件已改变，请重新检查。')
        if not getattr(sys,'frozen',False):raise UpdateError('请使用发行版安装更新。')
        self.preflight(0)
        start_installer(self.root,self.bundle,Path(sys.executable),stage)
        self.exit()
