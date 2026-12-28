"""Model selection, placement and original cartographic materials for the local preview."""
import math
import re
import numpy as np
import contourpy
from scipy.ndimage import gaussian_filter
from scipy.spatial.transform import Rotation

CASES={'village':['I-7','I-6'],'castle':['E-3','E-4','F-3','F-4','Castle/Set_HyruleCastle_IslandGround_A'],
       'peaks':['G-6','G-7']}
HOUSES=r'TwnObj_Village_Hateno(?:House_A|HouseRoof|Tailor_A|HouseUme|Windmill|SakuradaHouse_A|Barn_A|AnimalShed|Gate|WoodBridge|BridgeWood|School_A|SchoolGate|Pharmacy|Church_A|Kitchen_A|ChickenShed|SiloBox|Well)'
FORT=r'TwnObj_HyruleCastle(?:Ground_(?:Cliff|Area|Culling)|_A_0|_CitadelBase|_SecondCitadel|_ThirdCitadel|_GateBridge|_Arbor|Bridge|Wall(?:Gate|WatchTower|Tower|Parts|Connect|Flag)|EntranceDoor)'
OTHER=r'(?:TwnObj_StableHostel(?:Snow|Tent)?_A_01|TwnObj_StoneBridge_A_01|FldObj_MountainFutago(?:LumpRock|Scaffold)_A_0[12]|FldObj_Cannon_A_01|FldObj_Bridge\w+|DgnObj_ZonauShrineEntrance_A_01)$'
INCLUDE=re.compile('|'.join([HOUSES,FORT,OTHER]))
SKIP=re.compile('decal|crack|shadow|interior|leak|grass|ivy|bush|waterfall|aura|seal|warp|silhouette|collision|_alp|debris',re.I)

def place(game,area):
    for code in CASES[area]:
        for mode in ('Static','Dynamic'):
            entities=game.actors('Banc/MainField/'+code+'_'+mode+'.bcett.byml.zs')
            for a in entities:
                if code.startswith('Castle/') and a['Gyaml']=='MergedActorUnifiedPrefab':
                    at=np.array(a['Translate'])
                    for child in game.actors(a['Dynamic']['BancPath']+'.zs'):
                        yield child,at+child.get('Translate',[0,0,0])
                elif 'Translate' in a:yield a,np.array(a['Translate'])

def shrine():
    # Low-poly stone egg and luminous torii-like spiral entrance.
    def ring(x,y,z,r,height):
        u=np.arange(17)*math.pi/8
        return np.stack((x+r*np.cos(u),y+height*np.sin(u),np.full_like(u,z)),axis=1)
    def join(a,b):
        return np.vstack((np.stack((a[:-1],a[1:],b[1:]),1),np.stack((b[1:],b[:-1],a[:-1]),1)))
    a=None
    for h,r in [(-2,7.1),(2,7.5),(7,6.4),(12,4.6),(15.3,2.7),(16,0.1)]:
        b=ring(0,-5,h,r,r)[:,[0,2,1]]
        if a is not None:yield 'pillar',join(a,b)
        a=b
    yield 'glass',join(ring(0,3.3,2.21,3.1,3.2),ring(0,3.3,2.22,.01,.01))
    yield 'glow',join(ring(0,3.3,2.42,3.5,3.6),ring(0,3.3,2.45,3.02,3.12))
    yield 'gold',join(ring(0,3.3,2.35,3.87,4),ring(0,3.3,2.38,3.54,3.65))
    for x in (-5,5):
        a=np.array([[x-1,0,0],[x+1,0,0],[x+1,0,3],[x-1,0,3],[x-1,0,0]],float)
        yield 'pillar',join(a-[0,2,0],a+[0,6,0])

def color(name,mat,seed):
    s=mat.lower()
    fort='Castle' in name
    roof=['bd573b','ab4935','b36a3d','3e7f81','964431'][seed%5]
    if 'shrine' in name.lower():return dict(glow='61ffe1',gold='fbd576',glass='11534c',pillar='717566')[mat]
    if 'CastleGround_' in name:return '8a7652'
    if 'MountainFutago' in name:return '918057'
    if 'StoneBridge' in name:return 'c7b591'
    if 'flag' in s:return '9d4147'
    if 'glass' in s or 'window' in s:return '274457' if fort else '386367'
    if 'glow' in s or 'light' in s:return 'ffcf77'
    if 'roof' in s or 'tile' in s and fort and 'tottile' not in s:return '324e66' if fort else roof
    if 'gold' in s or 'accessory' in s or 'metal' in s:return 'b88b51'
    if 'wood' in s or 'rope' in s:return '855130'
    if 'cloth' in s:return 'b33d32' if 'red' in s else 'f5deb1'
    if 'stone' in s or 'rock' in s:return '8c8374' if fort else 'aca496'
    if 'cannon' in s:return '457885'
    if fort:
        if 'builparts' in s:return 'b29973'
        return 'c1b7a4'
    if 'hatenohouse' in s and 'builparts' in s:return roof
    if 'edge' in s or 'etc' in s:return '9b7043'
    return 'ecd5ac'

def plan_sections(pts,datum,bridge):
    """Trace projected wall and roof sections. Concave buildings keep their courtyards."""
    xyz=pts.reshape(-1,3,3)
    xz=xyz[:,:,[0,2]]
    # Rasterize the upper envelope in batches, using real triangle coverage.
    low=xz.min(axis=(0,1))
    scale=5 if np.ptp(xz,axis=(0,1)).max()<70 else 2
    plane=(xz-low)*scale+4
    w,h=(plane.max(axis=(0,1))+6).astype(int)
    depth=np.full(h*w,-1000.,'f')
    starts=np.floor(plane.min(axis=1)).astype(int)
    span=np.ceil(plane.max(axis=1)).astype(int)-starts+1
    for start in range(0,len(plane),160):
        sl=slice(start,start+160)
        count=span[sl].prod(axis=1)
        ids=np.repeat(np.arange(start,start+len(count)),count)
        i=np.arange(len(ids))-np.repeat(count.cumsum()-count,count)
        x=starts[ids,0]+i%span[ids,0];z=starts[ids,1]+i//span[ids,0]
        a,b,c=np.moveaxis(plane[sl].copy(),1,0)
        b-=a;c-=a
        det=b[:,0]*c[:,1]-b[:,1]*c[:,0]
        det[np.abs(det)<1.e-6]=np.nan
        ii=ids-start
        dx=x-a[ii,0];dz=z-a[ii,1]
        u=(dx*c[ii,1]-dz*c[ii,0])/det[ii]
        v=(dz*b[ii,0]-dx*b[ii,1])/det[ii]
        ok=(u>=0)&(v>=0)&(u+v<=1)
        y=xyz[ids,:,1]
        height=y[:,0]*(1-u-v)+y[:,1]*u+y[:,2]*v
        np.maximum.at(depth,(z*w+x)[ok],height[ok])
    grid=depth.reshape(h,w)
    height=grid.max()-datum
    levels=[(6 if bridge else 4,datum-(5 if bridge else .65))]
    if height>=5 and not bridge:levels.append((5,datum+height*.45))
    for kind,level in levels:
        mask=gaussian_filter((grid>level).astype('f'),.72)
        for path in contourpy.contour_generator(z=mask).lines(.51):
            if len(path)<12:continue
            area=abs(np.dot(path[:-1,0],np.diff(path[:,1])))
            if area<scale*scale*(2 if kind==5 else 5):continue
            p=low+(path-4)/scale
            yield kind,simplify(p,.19 if scale==5 else .4)


def simplify(points,tolerance):
    keep=np.zeros(len(points),bool)
    keep[0]=keep[-1]=True
    stack=[(0,len(points)-1)]
    while stack:
        l,r=stack.pop()
        if l+1==r:continue
        x,y=(points[l+1:r]-points[l]).T
        dx,dy=points[r]-points[l]
        if dx*dx+dy*dy<.0001:d2=x*x+y*y
        else:d2=(dx*y-dy*x)**2/(dx*dx+dy*dy)
        i=d2.argmax()
        if d2[i]<=tolerance*tolerance:continue
        m=l+i+1
        keep[m]=True
        stack.extend(((l,m),(m,r)))
    return points[keep]


def buildings(game,area,ox,oz,r):
    data=bytearray()
    batches=[];footprints=[];seen=set();counts={}
    for a,at in place(game,area):
        nm=a['Gyaml']
        if not INCLUDE.match(nm) or nm.endswith('_Far') or abs(at[0]-ox)>r-12 or abs(at[2]-oz)>r-12:continue
        if at[1]>790 or ('Shrine' in nm and at[1]<100):continue
        stamp=(nm,*np.rint(at*10).astype(int))
        if stamp in seen:continue
        seen.add(stamp)
        if 'Shrine' in nm:
            chunks=list(shrine());method='procedural'
        else:
            key=next((s for s in ['Far_'+nm,nm,nm+'_Far'] if s in game.models),None)
            if key is None:continue
            # Prefer far meshes; preserve the central keep's layered roofs and windows.
            chunks=game.mesh(key,1 if nm=='TwnObj_HyruleCastle_A_01' else 2)
            method='far' if key.startswith('Far_') else 'reduced'
        rot=Rotation.from_euler('xyz',a.get('Rotate',[0,0,0])).as_matrix()
        scale=np.asarray(a.get('Scale',[1,1,1]))
        points=[];colors=[]
        for mat,tri in chunks:
            if SKIP.search(mat) or not len(tri):continue
            xyz=(tri*scale)@rot.T
            cross=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
            size=np.linalg.norm(cross,axis=1)
            ok=size>.026
            if not ok.any():continue
            xyz=xyz[ok];normal=np.abs(cross[ok,1]/size[ok])
            tint=color(nm,mat,int(a.get('Hash',0)))
            c=np.tile(np.array(list(bytes.fromhex(tint)),dtype='u1'),(len(xyz),1))
            if 'Castle' in nm and ('HCC' in mat or 'Royal' in mat or 'Builparts' in mat):
                c[(normal>.26)&(normal<.88)&(xyz[:,:,1].mean(axis=1)>24)]=[52,79,96]
            if 'Hateno' in nm and ('House' in nm or 'Church' in nm or 'Windmill' in nm or 'Tailor' in nm) and not ('Wing' in nm or 'Shaft' in nm):
                sloped=(normal>.35)&(normal<.94)&(xyz[:,:,1].mean(axis=1)>5)
                c[sloped]=[182,76,45] if 'Windmill' not in nm else [48,107,119]
            points.append(xyz);colors.append(c)
        if not points:continue
        pts=np.vstack(points).reshape(-1,3)+at
        pts[:,1]-=106
        if np.ptp(pts,axis=0).max()>420:continue
        height=float(at[1]-106)
        # A common datum preserves the geometry where towers meet the central keep.
        if area=='castle' and at[1]>300:height=323.
        if 'Windmill' in nm and 'Wing' in nm:height-=16.5
        arr=np.zeros(len(pts),dtype=[('xyz','<i2',3),('datum','<i2'),('rgb','u1',3),('object','u1')])
        packed=np.rint((pts-[ox,0,oz])*32)
        if np.max(abs(packed))>32767:continue
        arr['xyz']=packed
        arr['datum']=round(height*32)
        arr['rgb']=np.repeat(np.vstack(colors),3,0)
        rock='CastleGround_' in nm or 'MountainFutago' in nm
        arr['object']=3 if rock else 1 if 'Castle' in nm else 2 if 'Shrine' in nm else 0
        lo=pts.min(0);hi=pts.max(0)
        first=len(data)//12
        data.extend(arr.tobytes())
        batches.append([first,len(pts),*np.round(lo,2).tolist(),*np.round(hi,2).tolist(),round(height,2)])
        counts[method]=counts.get(method,0)+1
        if rock or len(pts)<30 or np.ptp(pts,axis=0)[[0,2]].min()<3 or 'Wing' in nm or 'Roof' in nm or 'Flag' in nm:continue
        if np.ptp(pts[:,[0,2]],axis=0).max()>220:continue
        if 'Castle' in nm and at[1]<30:continue
        footprints.extend(plan_sections(pts,float(at[1]-106),'Bridge' in nm))
    print(area,'models',counts,flush=True)
    return data,batches,footprints
