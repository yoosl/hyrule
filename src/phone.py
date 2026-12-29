"""Opt-in local companion map. No desktop routes or paths are exposed."""
import ctypes
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PRIVATE=tuple(ipaddress.ip_network(c) for c in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))

def local_interfaces():
    """Only local IPv4 interfaces, including machines without hostname DNS."""
    addresses=set()
    if os.name=='nt':
        size=ctypes.c_ulong()
        query=ctypes.windll.iphlpapi.GetIpAddrTable
        query(None,ctypes.byref(size),False)
        if 4<=size.value<=1048576:
            buf=ctypes.create_string_buffer(size.value)
            if query(buf,ctypes.byref(size),False)==0:
                # MIB_IPADDRTABLE, then 24-byte MIB_IPADDRROW entries.
                n=min(int.from_bytes(buf[:4],'little'),(len(buf)-4)//24)
                for i in range(n):
                    start=4+i*24
                    flags=int.from_bytes(buf[start+22:start+24],'little')
                    if not flags & (0x40|0x80):
                        addresses.add(socket.inet_ntoa(buf[start:start+4]))
    if not addresses:
        try:
            addresses.update(v[4][0] for v in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET,socket.SOCK_STREAM))
        except OSError:
            pass
    return sorted((a for a in addresses if any(ipaddress.ip_address(a) in n for n in PRIVATE)),
                  key=lambda a:(not a.startswith('192.168.'),a))

def public_point(point):
    if not point or point.get('l') not in ('ground','sky','depths'):return None
    return {k:point[k] for k in ('x','y','h','l','yaw','estimated') if k in point}

def places(web,world):
    names=json.loads((web/'names.en.json').read_bytes())
    names.update(json.loads((web/'en.json').read_bytes()))
    japanese=json.loads((web/'names.ja.json').read_bytes())
    japanese.update(json.loads((web/'ja.json').read_bytes()))
    rows=[]
    for kind in ('town','stable','tower','shrine','root','well','cave','device'):
        for plane,x,y,h,name,_,_ in world['rows'][kind]:
            text=world['strings'][name]
            label=names.get(text)
            if not label:
                pieces=text.replace(' · ',' ').split(' ')
                label=' '.join(names.get(p,p) for p in pieces)
            jp=japanese.get(text) or ''.join(japanese.get(p,p) for p in text.replace(' · ',' ').split())
            rows.append([plane,x,y,h,kind,text,label,jp])
    return json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()

class BrowserServer(ThreadingHTTPServer):
    """Allow OS-assigned ports, including hosts with a low dynamic port range."""
    daemon_threads=True
    allow_reuse_address=False

    def __init__(self, ip, handler):
        # Browsers reject some ports even on loopback. Retry before giving
        # the URL to WebView2 or creating the phone's QR code.
        blocked={1719,1720,1723,2049,3659,4045,5060,5061,6000,6566,
                 6665,6666,6667,6668,6669,6697,10080}
        for _ in range(8):
            super().__init__((ip,0),handler)
            if self.server_port>1023 and self.server_port not in blocked:
                return
            super().server_close()
        raise OSError('No suitable local browser port')


class MapServer(BrowserServer):
    request_queue_size=24
    def __init__(self,ip,assets,web,location):
        self.key=secrets.token_urlsafe(24)
        self.location=location
        self.assets=assets
        self.last_seen=0
        self.active=True
        self.permits=threading.BoundedSemaphore(20)
        self.static={url:((web/f).read_bytes(),mime+'; charset=utf-8') for url,f,mime in (
            ('/','phone.html','text/html'),('/map.css','phone.css','text/css'),('/map.js','phone.js','text/javascript'))}
        # Never expose local ROM textures on the phone's public script endpoint.
        script, mime = self.static['/map.js']
        self.static['/map.js'] = ((web/'symbols.js').read_bytes()+b'\n'+(web/'weather.js').read_bytes()+b'\n'+script, mime)
        self.static.update(assets.fonts)
        self.catalog=places(web,json.loads(assets.world))
        super().__init__(ip,MapRequest)
        self.host=ip+':'+str(self.server_port)
        self.origin='http://'+self.host
        self.url=self.origin+'/#'+self.key

    def verify_request(self,sock,addr):
        address=ipaddress.ip_address(addr[0])
        return self.active and (addr[0]==self.server_address[0] or any(address in net for net in PRIVATE))

    def process_request(self,request,address):
        if not self.permits.acquire(False):
            self.shutdown_request(request)
            return
        super().process_request(request,address)

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.permits.release()

    def handle_error(self,request,client_address):
        import sys
        if not isinstance(sys.exc_info()[1],(ConnectionError,TimeoutError)):
            super().handle_error(request,client_address)

class MapRequest(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='Hyrule'
    sys_version=''
    timeout=6
    def log_message(self,*args):pass

    def reply(self,body=b'',mime='text/plain',code=200):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if code!=200 or not self.server.active:
            self.close_connection=True
            self.send_header('Connection','close')
        self.end_headers()
        self.wfile.write(body)

    def reject(self):
        self.reply(code=405)
    do_POST=do_DELETE=do_PUT=do_OPTIONS=do_HEAD=do_PATCH=reject

    def do_GET(self):
        s=self.server
        if (not s.active or self.headers.get_all('Host')!=[s.host] or self.headers.get('Origin',s.origin)!=s.origin
                or self.headers.get('Sec-Fetch-Site') in ('cross-site','same-site')
                or self.headers.get('Content-Length','0')!='0' or 'Transfer-Encoding' in self.headers):
            return self.reply(code=403)
        if self.path in s.static:return self.reply(*s.static[self.path])
        if not secrets.compare_digest(self.headers.get('X-Hyrule-Key','').encode(),s.key.encode()):
            return self.reply(code=403)
        if self.path=='/position':
            s.last_seen=time.monotonic()
            return self.reply(json.dumps(s.location(),allow_nan=False).encode(),'application/json')
        if self.path=='/places':return self.reply(s.catalog,'application/json')
        if re.fullmatch(r'/image/tiles/(?:sky|ground|depths)/[3-6]/\d{1,2}_\d{1,2}\.webp',self.path) and self.path in s.assets.images:
            return self.reply(*s.assets.images[self.path])
        if self.path in s.assets.hd:
            pack,entry=s.assets.hd[self.path]
            return self.reply(pack.read(entry),'image/webp')
        return self.reply(code=404)

class PhoneMap:
    def __init__(self,assets,web,location,interfaces=local_interfaces):
        self.assets,self.web,self.location=assets,web,location
        self.interfaces=interfaces
        self.lock=threading.Lock()
        self.server=None
        self.qr=None
        self.closed=False

    def stop(self):
        server=self.server
        self.server=None
        self.qr=None
        if server:
            server.active=False
            server.shutdown()
            server.server_close()

    def close(self):
        with self.lock:
            self.closed=True
            self.stop()

    def command(self,body):
        if not isinstance(body,dict):raise ValueError()
        op=body.get('action')
        if op not in ('status','start','stop','refresh') or set(body)!=({'action','ip'} if op=='start' else {'action'}):
            raise ValueError()
        with self.lock:
            if self.closed:raise ValueError()
            if op=='stop':self.stop()
            choices=self.interfaces()
            if self.server and self.server.server_address[0] not in choices:self.stop()
            if op in ('start','refresh'):
                ip=body.get('ip') if op=='start' else self.server and self.server.server_address[0]
                if not ip or ip not in choices:raise ValueError()
                import segno
                server=MapServer(ip,self.assets,self.web,self.location)
                try:
                    qr=segno.make_qr(server.url,error='m').svg_data_uri(scale=6,border=4,light='white')
                    worker=threading.Thread(target=server.serve_forever,args=(.15,),daemon=True)
                    worker.start()
                except Exception:
                    server.server_close()
                    raise
                self.stop()
                self.server,self.qr=server,qr
            s=self.server
            result=dict(choices=choices,active=bool(s))
            if s:
                result.update(ip=s.server_address[0],url=s.url,qr=self.qr,connected=bool(s.last_seen and time.monotonic()-s.last_seen<6))
            return result
