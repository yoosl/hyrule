"""Serve a local simulation or export a static directory for HTTPS hosting. No uploads."""
import argparse,base64,hashlib,json,os,re,shutil,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from atlas_data import digest,FILES


def index(build):
    raw=(build/'atlas-release.json').read_bytes()
    data=json.loads(base64.b64decode(json.loads(raw)['payload']))
    version=(ROOT/'VERSION').read_text('utf8').strip()
    if data['version']!=version:raise ValueError('程序和 VERSION 不一致')
    program=build/('hyrule-'+version+'.exe')
    objects={}
    for name in ('program',*FILES):
        f=data['files'][name]
        file=program if name=='program' else ROOT/'data'/name
        if file.stat().st_size!=f['size'] or digest(file)!=f['sha256']:
            raise ValueError('文件内容与签名清单不一致 '+name)
        objects['objects/'+f['sha256']]=file
    return raw,objects

def serve(raw,objects,port=0):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=='/latest.json':
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif self.path[1:] in objects:
                file=objects[self.path[1:]]
                with file.open('rb') as src:
                    size=os.fstat(src.fileno()).st_size
                    req=re.fullmatch(r'bytes=([0-9]{1,18})-',self.headers.get('Range',''))
                    start=int(req[1]) if req else 0
                    if start>=size and req:
                        self.send_response(416)
                        self.send_header('Content-Range',f'bytes */{size}')
                        self.end_headers()
                        return
                    self.send_response(206 if req else 200)
                    self.send_header('Accept-Ranges','bytes')
                    if req:self.send_header('Content-Range',f'bytes {start}-{size-1}/{size}')
                    self.send_header('Content-Type','application/octet-stream')
                    self.send_header('Content-Length',str(size-start))
                    self.end_headers()
                    src.seek(start)
                    try:shutil.copyfileobj(src,self.wfile)
                    except ConnectionError:pass
            else:self.send_error(404)
        def log_message(self,*args):pass
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def export(raw,objects,target,base=None,github=False):
    unchanged=set()
    if base:
        meta=json.loads((ROOT/'versions'/(base+'.json')).read_text('utf8'))
        unchanged=set(meta['resources'].values())
    target.mkdir(parents=True,exist_ok=False)
    if not github:(target/'objects').mkdir()
    for key,src in objects.items():
        if key[8:] not in unchanged:
            dest=target/(key[8:]+'.bin' if github else key)
            shutil.copyfile(src,dest)
            if digest(dest)!=key[8:]:raise ValueError(key)
    (target/'latest.json').write_bytes(raw)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=18261)
    parser.add_argument('--export',type=Path,help='导出到一个新的静态发布目录')
    parser.add_argument('--github',action='store_true',help='将静态目录导出为 GitHub Releases 的扁平附件')
    parser.add_argument('--base',choices=[p.stem for p in (ROOT/'versions').glob('v*.json')])
    parser.add_argument('--build',action='store_true',help='从未发布的 .build/out 读取')
    args=parser.parse_args()
    if args.github and not args.export:parser.error('--github 请同时指定 --export')
    raw,objects=index(ROOT/'.build/out' if args.build else ROOT)
    if args.export:
        export(raw,objects,args.export,args.base,args.github)
        print('已生成本地发布目录',args.export)
    else:
        with serve(raw,objects,args.port) as server:
            print('本机更新源 http://127.0.0.1:'+str(server.server_port)+'  按 Ctrl+C 停止',flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
