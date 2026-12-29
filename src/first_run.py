"""First-run choices are staged separately from the active save monitor."""
import json
import re
import threading
from pathlib import Path

from saves import Monitor

MODES=('auto','file','folder','manual')

def slot_ok(value):
    return isinstance(value,str) and re.fullmatch(r'auto|p\d{1,2}u\d{1,3}(s\d{2})?',value)

class FirstRun:
    def __init__(self,home,monitor):
        self.path=home/'入门设置.json'
        self.first=not self.path.exists() and not any((home/f).is_file() for f in
            ('language.json','界面主题.json','存档联动.json','手动进度.json','桌面窗口.json','地图分类.json','上次视野.json'))
        self.config=dict(mode='auto',slot='auto',edition='all',layer='ground')
        self.candidate=None
        self.lock=threading.Lock()
        self.visible=True
        try:
            data=json.loads(self.path.read_text('utf8'))
            if not self.valid(data):return
            self.config={k:data[k] for k in self.config}
            if data['mode'] in ('folder','file'):
                chosen=Path(data['path'])
                if not chosen.is_absolute() or str(chosen).startswith('\\\\'):raise ValueError()
                # Do not silently switch to another profile if a drive is missing.
                monitor.root,monitor.custom,monitor.origin=chosen,None,'手动目录' if data['mode']=='folder' else '手动文件'
        except (OSError,KeyError,TypeError,ValueError):
            self.config.update(mode='auto',slot='auto')

    @staticmethod
    def valid(data):
        return (isinstance(data,dict) and data.get('mode') in MODES and slot_ok(data.get('slot'))
                and data.get('edition') in ('base','zgw','all') and data.get('layer') in ('sky','ground','depths'))

    def status(self):
        return dict(self.config,first=self.first and self.visible)

    def preview(self,app,source):
        if source not in ('current','auto','manual','folder','file'):raise ValueError()
        if source=='manual':
            self.candidate=None
            return dict(mode='manual',slots=[])
        mon=Monitor(app.monitor.index,app.monitor.discover)
        mode=source
        if source=='current':
            with app.lock:
                mon.root,mon.custom,mon.origin=app.monitor.root,app.monitor.custom,app.monitor.origin
            mode={'手动文件':'file','手动目录':'folder'}.get(mon.origin,'auto')
        elif source in ('file','folder'):
            chosen=app.choose(source,app.monitor.root)
            if chosen is None:return dict(cancelled=True)
            if str(chosen).startswith('\\\\'):raise ValueError()
            result=mon.select(source,chosen)
            if not result.get('ok'):return result
        overview=mon.get()
        slots=overview.get('slots',[])
        self.candidate=(mode,mon,slots)
        return dict(mode=mode,slots=slots,issue=overview.get('error'))

    def handle(self,app,data,write):
        if data is None:return self.status()
        if not isinstance(data,dict):raise ValueError()
        with self.lock:
            if set(data)=={'preview'}:return self.preview(app,data['preview'])
            if data=={'cancel':True}:
                self.candidate=None
                return self.status()
            if data=={'skip':True}:
                if self.first:write(self.path,self.config)
                self.first=False
                self.candidate=None
                return self.status()
            if not self.valid(data) or set(data)!=set(self.config):raise ValueError()
            config=dict(data)
            mode=config['mode']
            if mode!='manual':
                if not self.candidate or self.candidate[0]!=mode:raise ValueError()
                _,mon,slots=self.candidate
                if config['slot']!='auto' and not any(config['slot'] in (s['group'],s['id']) for s in slots):
                    raise ValueError()
                if mode in ('file','folder'):config['path']=str(mon.root)
            elif config['slot']!='auto':raise ValueError()
            with app.lock:
                write(self.path,config)
                if mode!='manual':app.monitor=mon
                app.current=None
                app.environment.reset()
                app.trail.detach()
                app.live.close()
                app.tracking.baseline=None
                self.first=False
                self.candidate=None
                self.config=dict(data)
            return self.status()
