"""Read only update metadata and objects addressed by a signed inventory."""
import re,zipfile,stat
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler,ProxyHandler
from urllib.error import HTTPError
from atlas_data import update_path

OFFICIAL_FEED='github:yoosl/hyrule'
ACTIVE='atlas-release.json'
MAX_META=131072
GITHUB=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}')
CDN={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com',
     'github-releases.githubusercontent.com'}

class UpdateError(Exception):
    pass

def source_url(s,folder=False):
    if type(s)!=str or len(s)>1024:raise ValueError()
    if not s:return ''
    if s.startswith('folder:') and folder:
        if not Path(s[7:]).is_absolute() or '\x00' in s:raise ValueError()
        return s
    if s.startswith('github:'):
        repo=s[7:].strip('/').removesuffix('.git')
        if not GITHUB.fullmatch(repo) or repo.split('/')[1] in ('.','..'):raise ValueError()
        return 'github:'+repo
    if any(c in s for c in '\\?#@') or any(ord(c)<=32 for c in s):raise ValueError()
    u=urlsplit(s)
    if not u.hostname or u.port==0 or u.username or (u.scheme!='https' and
           not (u.scheme=='http' and u.hostname in ('127.0.0.1','::1'))):
        raise ValueError('需要 HTTPS 地址')
    return s.rstrip('/')

class Direct(HTTPRedirectHandler):
    def __init__(self,github):
        self.github=github
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if not self.github or u.scheme!='https' or u.hostname not in CDN or u.username is not None or u.port not in (None,443):
            return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def address(url,part):
    if url.startswith('github:'):
        asset='latest.json' if part=='latest.json' else part.split('/')[-1]+'.bin'
        return 'https://github.com/'+url[7:]+'/releases/latest/download/'+asset
    return url+'/'+part

def open_feed(root,url,part,offset=0):
    if not url or url.startswith('folder:'):
        directory=Path(url[7:]) if url else root/'UpdateFeed'
        path=directory/part
        if not url and part=='latest.json' and not path.is_file():path=root/ACTIVE
        fp=path.open('rb')
        if offset:fp.seek(offset)
        return fp
    local=urlsplit(url).hostname in ('127.0.0.1','::1')
    opener=build_opener(Direct(url.startswith('github:')),*([ProxyHandler({})] if local else []))
    headers={'Accept-Encoding':'identity','Cache-Control':'no-cache','User-Agent':'HyruleAtlas-Updater/1'}
    if offset:headers['Range']='bytes='+str(offset)+'-'
    res=opener.open(Request(address(url,part),headers=headers),timeout=15)
    if res.status not in ((200,206) if offset else (200,)):
        res.close()
        raise UpdateError('发布目录没有返回所需文件。')
    return res

def ranged(root,url,item,offset):
    part='objects/'+item['sha256']
    try:
        res=open_feed(root,url,part,offset)
    except HTTPError as e:
        if e.code!=416 or not offset:raise
        e.close()
        return open_feed(root,url,part),0
    if offset and hasattr(res,'status'):
        if res.status==200:return res,0
        size=item['size']
        if res.headers.get('Content-Range')!=f'bytes {offset}-{size-1}/{size}':
            res.close()
            return open_feed(root,url,part),0
    return res,offset

def program_name(release):
    prefix='hyrule' if release.get('brand')=='hyrule' else '王国之泪实时地图'
    return prefix+'-'+release['version']+'.exe'

class Package:
    """No extraction to member paths. Never execute a launcher, updater or script from a ZIP."""
    def __init__(self,path):
        self.path=path
        self.names={}
        with zipfile.ZipFile(path) as z:
            if len(z.infolist())>256:raise UpdateError('压缩包条目过多。')
            for entry in z.infolist():
                name=entry.filename
                if (not name or '\\' in name or ':' in name or name.startswith('/') or
                        any(v in ('.','..','') for v in name.rstrip('/').split('/')) or
                        stat.S_ISLNK(entry.external_attr>>16) or entry.flag_bits&1 or name in self.names):
                    raise UpdateError('压缩包包含不受支持的路径或重复条目。')
                self.names[name]=entry.file_size
        self.prefix=''
        self.embedded=None

    def manifest(self):
        matches=[k for k in self.names if k in (ACTIVE,'data/.hyrule/'+ACTIVE) or k.endswith('/'+ACTIVE) and k.count('/')==1]
        if len(matches)!=1 or self.names[matches[0]]>MAX_META:
            raise UpdateError('未找到唯一的签名清单，请使用 v1.1 以后的地图发行包。')
        self.prefix=matches[0][:-len(ACTIVE)]
        with zipfile.ZipFile(self.path) as z,z.open(matches[0]) as f:return f.read(MAX_META+1)

    def member(self,release,key,repair=False):
        item=release['files'][key]
        paths=[program_name(release)] if key=='program' else [
            'data/'+update_path(key,item['sha256']),'data/'+key]
        if self.prefix=='data/.hyrule/' and key!='program':
            return next((p for p in paths if self.names.get(p)==item['size']),None)
        for part in paths:
            for name,n in self.names.items():
                if name!=self.prefix+part and not (repair and name.endswith('/'+part) and name.count('/')==part.count('/')+1):
                    continue
                if n==item['size']:return name
        if repair and key!='program' and self.names.get('hyrule.exe',0)>2*1024**2:
            if self.embedded is None:self.read_embedded()
            part=self.embedded.get(key)
            if part and part[1]==item:return part
        return None

    def read_embedded(self):
        # v1.2.6 delivered resources inside the EXE. Read bytes only, never
        # execute or extract the launcher from an archive selected for repair.
        from single_file import MAGIC
        from updates import verify
        self.embedded={}
        size=self.names['hyrule.exe']
        if size>1073741824+3*1024**2:return
        with zipfile.ZipFile(self.path) as z,z.open('hyrule.exe') as stream:
            stream.seek(size-16)
            n=int.from_bytes(stream.read(4),'little')
            if stream.read(12)!=MAGIC or not 0<n<=MAX_META:return
            stream.seek(size-16-n)
            files=verify(stream.read(n),False)['files']
            pos=size-16-n-sum(f['size'] for f in files.values())
            if not 0<pos<=2*1024**2:return
            for k in sorted(files):
                self.embedded[k]=(pos,files[k])
                pos+=files[k]['size']

    def open(self,name):
        with zipfile.ZipFile(self.path) as z:
            if not isinstance(name,tuple):return z.open(name)
            import tempfile
            offset,item=name
            dst=tempfile.SpooledTemporaryFile(max_size=4*1024**2)
            try:
                with z.open('hyrule.exe') as stream:
                    stream.seek(offset)
                    left=item['size']
                    while left:
                        chunk=stream.read(min(left,1024**2))
                        if not chunk:raise UpdateError('离线包不完整，请重新选择。')
                        dst.write(chunk)
                        left-=len(chunk)
                dst.seek(0)
                return dst
            except BaseException:
                dst.close()
                raise
