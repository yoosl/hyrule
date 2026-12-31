"""Validate persistent atlas data. These files never contain game save records."""
import json

PLANES=('ground','sky','depths')

def require(value):
    if not value:
        raise ValueError('地图导航数据无效')

def fields(obj,names):
    require(type(obj) is dict and obj.keys()==set(names.split()))

def number(v,low,high):
    require(type(v) in (int,float) and low<=v<=high)

def text(value,limit):
    require(type(value) is str and len(value)<=limit and '\x00' not in value)
    value.encode('utf8')

def position(p):
    require(p['l'] in PLANES)
    number(p['x'],-6000,6000)
    number(p['y'],-5000,5000)

class Navigation:
    def __init__(self,home,resources):
        self.files={'/navigation':home/'图钉与路线.json','/view':home/'上次视野.json','/guidance':home/'寻宝导航.json'}
        self.files['/relief']=home/'立体地图.json'
        self.points={a['id']:len(a['points']) for a in resources.items if a['id'] in resources.wardrobe}
        self.categories=resources.categories

    def check_plan(self,obj):
        fields(obj,'pins stops warp show')
        require(type(obj['warp']) is bool and type(obj['show']) is bool)
        require(type(obj['pins']) is list and len(obj['pins'])<=200)
        for pin in obj['pins']:
            has_height=type(pin) is dict and pin.get('l')=='sky' and 'h' in pin
            fields(pin,'l x y title note color icon'+(' h' if has_height else ''))
            if has_height:number(pin['h'],0,4200)
            position(pin)
            text(pin['title'],36)
            text(pin['note'],180)
            require(pin['title'].strip() and pin['icon'] in ('pin','star','chest','gem','leaf','swords','cave','house'))
            require(type(pin['color']) is int and 0<=pin['color']<6)
        stops=obj['stops']
        require(type(stops) is list and len(stops)<=len(self.points))
        seen=set()
        for stop in stops:
            fields(stop,'id pt')
            key=stop['id']
            require(type(key) is str and key in self.points and key not in seen)
            require(type(stop['pt']) is int and 0<=stop['pt']<self.points[key])
            seen.add(key)

    def check_guidance(self,obj):
        # Old preference files predate automatic arrival. Keep their custom distances.
        require(type(obj) is dict)
        fields(obj,'arrival deviation radius auto radar filters'+(' autoEnd' if 'autoEnd' in obj else ''))
        require(type(obj.get('autoEnd', True)) is bool)
        for key,low,high in (('arrival',5,100),('deviation',0,1000),('radius',50,3000)):
            require(type(obj[key]) is int and low<=obj[key]<=high)
        require(type(obj['auto']) is bool and type(obj['radar']) is bool)
        filters=obj['filters']
        require(type(filters) is list and 1<=len(filters)<=6 and
                all(t in ('outfit','box','shrine','korok','cave','tower') for t in filters) and
                len(set(filters))==len(filters))

    def check_relief(self,obj):
        require(type(obj) is dict)
        switches=('sharp','detail','lines','models','depthDetail','depthBuildings','depthRocks','skyClouds','skySurface')
        fields(obj,'quality gain '+' '.join(key for key in (*switches,'brightness') if key in obj))
        if 'brightness' in obj:
            require(type(obj['brightness']) is int)
            number(obj['brightness'],60,150)
        for key in switches:
            if key in obj:require(type(obj[key]) is bool)
        require(obj['quality'] in ('auto','low','medium','high','ultra'))
        number(obj['gain'],1,3)

    def check_view(self,obj):
        fields(obj,'remember mini scene')
        require(type(obj['remember']) is bool and type(obj['mini']) is bool)
        s=obj['scene']
        if s is None:
            return
        require(obj['remember'])
        keys='x y l k fit mode library route source slot state onlyHere favs q exploring category worldQ here expanded page'
        require(type(s) is dict)
        def camera(v, allow_center=False, sky=False):
            has_center=allow_center and type(v) is dict and 'center' in v
            fields(v,'enabled yaw pitch'+(' center' if has_center else ''))
            require(type(v['enabled']) is bool)
            number(v['yaw'],-180,180)
            number(v['pitch'],12,90)
            if has_center:
                center=v['center']
                has_height=sky and type(center) is dict and 'h' in center
                fields(center,'x y k fit'+(' h' if has_height else ''))
                if has_height:number(center['h'],-500,4500)
                number(center['x'],-6000,6000)
                number(center['y'],-5000,5000)
                number(center['k'],.001,9)
                require(type(center['fit']) is bool)
        if 'relief' in s:
            keys+=' relief'
            camera(s['relief'])
        if 'views' in s:
            keys+=' views'
            require(type(s['views']) is dict)
            fields(s['views'],'ground depths'+(' sky' if 'sky' in s['views'] else ''))
            for name,view in s['views'].items():
                camera(view,True,name=='sky')
        fields(s,keys)
        position(s)
        number(s['k'],.001,9)
        for flag in ('fit','onlyHere','favs','exploring','here'):
            require(type(s[flag]) is bool)
        require(s['mode'] in ('list','grid','sets') and s['library'] in ('all','base','zgw'))
        require(s['route'] in ('all','box','other') and s['state'] in ('all','done','missing'))
        require(s['source'] in ('all','shop','trade','koltin','quest','npc','draw','modbox','swap','addon','extras'))
        require(s['slot'] in ('全部','头饰','上衣','下装','特殊'))
        text(s['q'],240)
        text(s['worldQ'],240)
        require(type(s['category']) is str and (not s['category'] or s['category'] in self.categories))
        require(type(s['page']) is int and 0<=s['page']<=5000)
        groups=s['expanded']
        require(type(groups) is list and len(groups)<=32 and all(type(v) is int and 0<=v<32 for v in groups))

    def handle(self,path,payload,write):
        dest=self.files[path]
        validate={'/navigation':self.check_plan,'/view':self.check_view,'/guidance':self.check_guidance,
                  '/relief':self.check_relief}[path]
        if payload is None:
            if not dest.exists():
                return {}
            data=json.loads(dest.read_text('utf-8-sig'))
            validate(data)
            return data
        validate(payload)
        write(dest,payload)
        return {'ok':True}
