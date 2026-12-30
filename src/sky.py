"""Player-generated Sky atlas. Assemble the islands in world coordinates,
keeping terrain, separate decks, voids and temple interiors independent.
"""
from array import array
from collections import defaultdict
from contextlib import closing
import hashlib
import math
import re
import struct
import sys

from landscape_job import Problem, plain
from map_icons import _archive, local_folders
from terrain import ENTRY, HEADER, SIZE, read_grid
from underworld import Bundle, Directory, MeshJob, Survey, encode, scene

SKY = re.compile(ENTRY.pattern.replace(b'/G_', b'/S_'))
SECTOR = re.compile(r'Banc/MainField/Sky/([\w-]+)_(Static|Dynamic)\.bcett\.byml\.zs')
SURFACES = (('StartIsland',4,1100), ('SmallZonauRuinsIsland',3,800))
# Match static architectural features in the local and world scenes. The
# world scenes also contain proxy hulls which must not cover the detailed decks.
TEMPLES = {
    'Wind': ('DgnObj_LargeDungeonWind_Hatch_A_01','DgnObj_LargeDungeonWind_SwitchShutter_A_04'),
    'Water': ('DgnObj_LargeDungeonWater_A_03','DgnObj_LargeDungeonWater_WaterGate')
}
INCLUDE = re.compile(
    r'SkyObj_|DgnObj_(?:ZonauShrineEntrance|JumpBoard|LargeDungeon(?:Wind|Water)|Water_|WaterPlane'
    r'|FloatingWaterTap|Terminal_|RitoSwitchBlock|ZoraSwitchBlock|SpurGear_|SwitchWheel_)'
    r'|FldObj_(?:Rito_(?:IceBase|Snow)|RockYellowOcher|ZonauRuinDebris|HugeMazeTorchStand'
    r'|StoneLanternFloor|WaterPlane|RiverEdge)|Obj_(?:TreeSky(?:Broadleaf|Apple|Dead|Stump)'
    r'|RockSetSnow|Zonau_RockRelief)|MinusObj_RuinStoneWall|CaveObj_(?:Sky|FirstIsland|Decoration)'
    r'|PicObj_IcicleBase')
OMIT = re.compile(r'_Far|_Fxmdl|Dummy|Invisible|AirWall|Liana|_Trunk|_AreaOnly|Vanish'
                  # Limit cascades to the sky layer. Omit ground-length falls,
                  # sludge variants, splash effects and quest-only water jets.
                  r'|WaterFall(?!Stone_|_Raimei_|_A_(?:02|1[4-9]|2[0-5])$)'
                  r'|_Effect|WaitingBoss|DoorArea|_Demo|_SecretStone|StopClimbing|SkyObj_Tar_|_far')
IDENTITY = (0,0,0, 1,0,0, 0,1,0, 0,0,1)


def transform(parent, actor):
    """Compose T * Rz * Ry * Rx * S, including rotated prefab origins.
    Columns are stored directly for WebGL. Subtract the atlas datum only once.
    """
    # A child placed at its prefab origin has no Translate field in BYML.
    x,y,z = actor.get('Translate',(0,0,0))
    rx,ry,rz = actor.get('Rotate', (0,0,0))
    sx,sy,sz = actor.get('Scale', (1,1,1))
    a,b,c,d,e,f = math.cos(rx),math.sin(rx),math.cos(ry),math.sin(ry),math.cos(rz),math.sin(rz)

    def apply(u,v,w,offset=False):
        return tuple((parent[i] if offset else 0)+u*parent[i+3]+v*parent[i+6]+w*parent[i+9]
                     for i in range(3))
    t = (apply(x,y,z,True) + apply(e*c*sx,f*c*sx,-d*sx)
         + apply((e*d*b-f*a)*sy,(f*d*b+e*a)*sy,c*b*sy)
         + apply((e*d*a+f*b)*sz,(f*d*a-e*b)*sz,c*a*sz))
    if not all(map(math.isfinite,t)) or max(map(abs,t[3:])) > 64:
        raise ValueError('Unsupported sky transform')
    return t


def align_temple(local, world, markers):
    """Recover a rigid horizontal transform and check a second, unrelated part."""
    def part(actors, name):
        row, = (a for a in actors if a['Gyaml']==name)
        return transform(IDENTITY,row)

    a,b = part(local,markers[0]),part(world,markers[0])
    # The first matrix column contains the rotated local X axis. Work in
    # matrices instead of subtracting Euler angles across the ±pi wrap.
    yaw = math.atan2(a[5],a[3])-math.atan2(b[5],b[3])
    c,s = math.cos(yaw),math.sin(yaw)
    frame = (b[0]-c*a[0]-s*a[2], b[1]-a[1], b[2]+s*a[0]-c*a[2],
             c,0,-s, 0,1,0, s,0,c)
    check, = (actor for actor in local if actor['Gyaml']==markers[1])
    if math.dist(transform(frame,check),part(world,markers[1]))>.03:
        raise ValueError('Inconsistent sky temple coordinates')
    return frame


def overview(blocks):
    grid = array('h', [0])*1200000
    count = 0
    for x,z,block in blocks:
        if len(block)!=SIZE or block[:16]!=HEADER:
            raise ValueError('Bad sky height tile')
        for pos,(alt,occupied) in enumerate(struct.iter_unpack('<ff',memoryview(block)[16:])):
            if occupied not in (0,1) or not math.isfinite(alt):
                raise ValueError('Unknown sky height')
            if occupied and 106 < alt < 4200:
                grid[(100*z+pos//100)*1200+100*x+pos%100] = round((alt-106)*4)
                count += 1
    if not 10000 < count < 100000:
        raise ValueError('Unexpected sky coverage')
    if sys.byteorder!='little':
        grid.byteswap()
    return grid.tobytes()


def page_origin(tag):
    # Central children of the 2 km terrain use the inner 1 km quadtree.
    match = re.fullmatch(rb'(13|24)([0-9A-F]{8})\.hght', tag)
    if not match:
        raise ValueError('Unknown sky page')
    level = int(match[1][1:])
    key = int(match[2],16)
    if key >= 1 << (level*2):
        raise ValueError('Invalid sky page address')
    return tuple((4 if level==3 else 0)+sum(((key>>(bit*2+axis))&1)<<bit for bit in range(level))
                 for axis in range(2))


def outline(buf, step):
    """Reduce the existing distant mesh by clustering adjacent vertices.
    Never add faces between unconnected triangles or neighbouring islands.
    """
    bins, sums, indices, seen = {}, [], [], set()
    at = 0
    while at<len(buf):
        n, = struct.unpack_from('<I',buf,at)
        at += 4+n
        size, = struct.unpack_from('<I',buf,at)
        at += 4
        end = at+size*16
        triangle = []
        for x,y,z in struct.iter_unpack('<fff4x',memoryview(buf)[at:end]):
            key = (math.floor(x/step),math.floor(y/step),math.floor(z/step))
            idx = bins.get(key)
            if idx is None:
                idx = bins[key] = len(sums)
                sums.append([x,y,z,1])
            else:
                s = sums[idx]
                s[0]+=x
                s[1]+=y
                s[2]+=z
                s[3]+=1
            triangle.append(idx)
            if len(triangle)==3:
                a,b,c = triangle
                if a!=b and b!=c and a!=c:
                    face = tuple(sorted(triangle))
                    if face not in seen:
                        seen.add(face)
                        indices.extend(triangle)
                triangle.clear()
        at = end
    return [(x/n,y/n,z/n) for x,y,z,n in sums],indices


def silhouette(name, buf, box):
    if name.startswith(('Obj_Tree','CaveObj_Decoration','SkyObj_WaterFall_A_')) or 'Ivy' in name:
        return None
    span = max(box[i+3]-box[i] for i in range(3))
    if span<31 and not re.search('JumpBoard|_Area_A_|AncientMemoryIsland|WaterPlane|WaterFallStone|Island_[A-Z]_[0-9]+',name):
        return None
    step = max(3.75,min(21,span*.112))
    vertices,faces = outline(buf,step)
    if not faces:
        return None
    kind = (2 if 'Wind' in name or 'Rito' in name else 3 if 'Maze' in name else
            4 if 'WaterPlane' in name else 5 if 'Water' in name or 'Zora' in name else 1)
    return vertices,faces,kind


def append_outline(out, shape, cell, instance, t):
    vertices,faces,kind = shape
    out.extend(struct.pack('<5I',cell,instance,kind,len(vertices),len(faces)))
    for x,y,z in vertices:
        out.extend(struct.pack('<fff', t[0]+x*t[3]+y*t[6]+z*t[9],
                               t[1]+x*t[4]+y*t[7]+z*t[10],
                               t[2]+x*t[5]+y*t[8]+z*t[11]))
    out.extend(struct.pack('<%dI'%len(faces),*faces))


class SkyDirectory(Directory):
    magic = b'HSK2'

    def complete(self):
        heights = {int(k[1:]) for k in self.records if k.startswith('h')}
        return ('c0' in self.records and 0 in heights and max(heights)<=512 and self.records['h0'][2]==2400000
                and all(self.records['h'+str(i)][2]==270400 for i in heights if i)
                and len(heights)-1==self.counts.get('pages')
                and sum(i>256 for i in heights)>=20 and sum(0<i<=256 for i in heights)>=60
                and self.counts.get('regions',0)>=60 and self.counts.get('models',0)>500
                and self.counts.get('temples')==2 and self.counts.get('mazes')==3
                and self.counts.get('cells',0)>50)


class SkySurvey(Survey):
    prefixes = ('Banc/MainField/Sky/', 'Banc/MainField/Merged/', 'Pack/Actor/', 'Model/',
                'Banc/MainField/LargeDungeon/', 'Banc/LargeDungeon/',
                'TerrainArc/StartIsland','TerrainArc/SmallZonauRuinsIsland')

    def heights(self, dst):
        pages = []
        for offset,(area,level,scale) in enumerate(SURFACES):
            base = 'TerrainArc/'+area
            info = self.raw(base+'.tscb')
            half,height = struct.unpack_from('<ff',info,16)
            if (info[:4]!=b'TSCB' or half!=500 or not math.isclose(height,scale,abs_tol=.001)
                    or struct.unpack_from('<f',info,88)!=(2**(level-2),)):
                raise ValueError('Unknown sky terrain scale')
            pattern = re.compile(base+'/'+str(level)+r'[0-9A-F]{8}\.hght\.ta\.zs')
            for key in sorted(k for k in self.index if pattern.fullmatch(k)):
                self.tick('skyFloor',10+min(len(pages)//12,8))
                # A nonzero altitude is not sufficient. Both material
                # planes flag hidden samples even under bridges and caverns.
                mate = key.replace('.hght.', '.mate.')
                materials = {tag:bytes(buf[:135200]) for tag,buf in _archive(self.read(mate))}
                for tag,buf in _archive(self.read(key)):
                    x,z = page_origin(tag)
                    number = 1+x+16*z+256*offset
                    if len(buf)<135200:
                        raise ValueError('Missing sky height samples')
                    mask = materials[tag.replace(b'.hght',b'.mate')]
                    if len(mask)!=135200:
                        raise ValueError('Missing sky terrain mask')
                    dst.put('h'+str(number),bytes(buf[:135200])+mask)
                    pages.append(number)
        return sorted(pages)

    def scenes(self):
        areas = defaultdict(set)
        entries = []
        for key in self.index:
            match = SECTOR.fullmatch(key)
            if match:
                areas[match[1]].add(match[2])
                entries.append((key,IDENTITY,match[1]))
        if len(areas)<60 or any(len(pair)!=2 for pair in areas.values()):
            raise ValueError('Missing sky scene')
        for temple,markers in TEMPLES.items():
            base = 'LargeDungeon/LargeDungeon'+temple
            local = ['Banc/'+base+'_'+kind+'.bcett.byml.zs' for kind in ('Static','Dynamic')]
            world = ['Banc/MainField/'+base+('_AllinArea' if temple=='Water' else '')
                     +'_'+kind+'.bcett.byml.zs' for kind in ('Static','Dynamic')]
            def parts(keys):
                return [a for key in keys for a in scene(self.read(key)).get('Actors',())
                        if a['Gyaml'] in markers]
            frame = align_temple(parts(local),parts(world),markers)
            entries.extend((key,frame,'Temple'+temple) for key in local)
        # Keep both halves of a scene and all of its nested prefabs together.
        # IDs are local to this cache. No game paths need to reach the UI.
        numbers = {name:i+1 for i,name in enumerate(sorted({name for _,_,name in entries}))}
        return [(key,t,numbers[name]) for key,t,name in entries],len(areas)

    def placements(self):
        rows, origins = defaultdict(list), {}
        seen, aliases = set(), {}
        pending, regions = self.scenes()
        for depth in range(5):
            children = []
            if len(pending)>10000:
                raise ValueError('Unexpected sky scene count')
            for i,(key,parent,group) in enumerate(sorted(pending,key=lambda a:self.index[a[0]])):
                if not i%16:
                    self.tick('skySurvey',19+min(1,depth)*2+i*9//len(pending))
                for actor in scene(self.read(key)).get('Actors',()):
                    if not depth and 'Translate' not in actor:
                        continue
                    name = actor['Gyaml']
                    dynamic = actor.get('Dynamic',{})
                    if name=='TerrainScene':
                        origins[dynamic.get('TerrainSceneName')] = (transform(parent,actor),group)
                        continue
                    if name.startswith('MergedActor'):
                        child = dynamic.get('BancPath','')+'.zs'
                        if child.startswith('Banc/MainField/Merged/') and child in self.index:
                            children.append((child,transform(parent,actor),group))
                        continue
                    if not INCLUDE.match(name) or OMIT.search(name):
                        continue
                    if name not in self.models:
                        if name not in aliases:
                            pack = 'Pack/Actor/'+name+'.pack.zs'
                            refs = set()
                            if pack in self.index:
                                for tag,buf in _archive(self.read(pack)):
                                    if tag.startswith(b'Component/ModelInfo/'):
                                        ref = scene(bytes(buf)).get('FmdbName')
                                        if ref in self.models and not OMIT.search(ref):
                                            refs.add(ref)
                            aliases[name] = next(iter(refs)) if len(refs)==1 else None
                        name = aliases[name]
                        if not name:
                            continue
                    t = transform(parent,actor)
                    x,y,z = t[:3]
                    if not (-5000<=x<5000 and -4000<=z<4000 and 350<y<4000):
                        continue
                    if any(math.hypot(*t[j:j+3])<.0001 for j in (3,6,9)):
                        continue
                    stamp = (name,*(round(v,4) for v in t))
                    if stamp not in seen:
                        rows[name].append((group,x,y-106,z,*t[3:]))
                        seen.add(stamp)
            pending = children
            if not pending:
                break
        if pending:
            raise ValueError('Nested sky scene limit')
        frames,terrain_groups = [],[]
        for key,_,scale in SURFACES:
            basis,group = origins[key]
            x,y,z = basis[:3]
            terrain_groups.append(group)
            if not (-5000<x<5000 and -4000<z<4000 and 106<y<3000):
                raise ValueError('Invalid sky terrain origin')
            # Both height rasters already run west to east in world space.
            # Applying the scene actor rotation again displaces the Faron cliffs.
            frames.append([x,y-106,z,scale])
        return rows,frames,regions,terrain_groups

    def islands(self, dst, pages):
        rows,frames,regions,terrain_groups = self.placements()
        models, cells, shapes = [], defaultdict(list), []
        for i,name in enumerate(sorted(rows)):
            self.tick('skyModels',30+i*64//len(rows))
            fine, count, box = self.mesh(name,0)
            if not count:
                continue
            far, reduced, _ = self.mesh(name,3)
            index = len(models)
            dst.put('m'+str(index*2),fine)
            if 0 < reduced < count:
                dst.put('m'+str(index*2+1),far)
            else:
                reduced = 0
            shapes.append(silhouette(name,far if reduced else fine,box))
            models.append([name,count,reduced,*box])
            for group,*t in rows[name]:
                cell = int((t[0]+5000)//400)+25*int((t[2]+4000)//400)
                cells[cell].append((group,index,*t))
        names = {m[0] for m in models}
        if ('SkyObj_CentralIsland_B_01' not in names or 'SkyObj_TempleOfTime_A_01' not in names
                or sum(n.startswith('SkyObj_Rito_Area_A_') for n in names)<6):
            raise ValueError('Missing main island meshes')
        for name,minimum in (('DgnObj_ZonauShrineEntrance_A_01',32),
                             ('SkyObj_AncientMemoryIsland_A_01',13),
                             ('SkyObj_SphereIsland_A_02',3)):
            if name not in names or len(rows[name])<minimum:
                raise ValueError('Missing sky landmark instances')
        if not {'DgnObj_LargeDungeonWind_A_01','DgnObj_LargeDungeonWind_Head_A_01',
                'DgnObj_LargeDungeonWater_A_01','DgnObj_LargeDungeonWater_A_02'} <= names:
            raise ValueError('Missing sky temples')
        for letter,n in zip('ABC',(8,8,4)):
            for part,total in [('Wall',4),('Parts',n)]:
                if not {f'SkyObj_HugeMaze{part}_{letter}_{i:02d}' for i in range(1,total+1)}<=names:
                    raise ValueError('Missing labyrinth section')
        zones, coarse, owners, envelopes = [], bytearray(), {}, []
        for cell,items in sorted(cells.items()):
            low, high, buf = [math.inf]*3, [-math.inf]*3, bytearray()
            owners[cell] = [item[0] for item in items]
            boxes = {}
            for position,(group,model,*t) in enumerate(items):
                bounds = boxes.setdefault(group,[math.inf]*3+[-math.inf]*3)
                if shapes[model]:
                    append_outline(coarse,shapes[model],cell,position,t)
                box = models[model][3:]
                for j in range(3):
                    a = b = t[j]
                    for i in range(3):
                        u = t[j+3+3*i]
                        p,q = u*box[i],u*box[i+3]
                        a += min(p,q)
                        b += max(p,q)
                    low[j],high[j] = min(low[j],math.floor(a)),max(high[j],math.ceil(b))
                    bounds[j] = min(bounds[j],math.floor(a))
                    bounds[j+3] = max(bounds[j+3],math.ceil(b))
                buf.extend(struct.pack('<I12f',model,*t))
            envelopes.extend([group,*bounds] for group,bounds in boxes.items())
            zones.append([cell,len(items),*low,*high])
            dst.put('s'+str(cell),buf)
        dst.put('c0',coarse)
        grouping = dict(terrain=terrain_groups,cells=owners,bounds=envelopes)
        dst.put('catalog',encode([models,zones,frames,pages,grouping]))
        return dict(models=len(models),cells=len(zones),objects=sum(map(len,cells.values())),
                    pages=len(pages),regions=regions,temples=2,mazes=3)


class SkyJob(MeshJob):
    prefix = 'sky-'
    filename = 'sky-detail-v1.bin'
    reader_class = SkyDirectory

    _sample_version = None
    _samples = None

    def near(self, x, north, height, previous):
        # Low flying islands overlap the elevation band of high mountains.
        # Only trust an occupied cell at the same altitude, never a blank cell.
        if not self.directory or not 260 < height < 900:
            return False
        with self.lock:
            if self.directory is None:
                return False
            version = self.directory.revision
            if version!=self._sample_version:
                self._samples = self.read(version,'h0')
                self._sample_version = version
            if not self._samples:
                return False
            i,j = int((x+6000)//10),int((5000-north)//10)
            if not (1<=i<1199 and 1<=j<999):
                return False
            tolerance = 48 if previous=='sky' else 23
            for row in range(j-1,j+2):
                for y in struct.unpack_from('<3h',self._samples,2*(1200*row+i-1)):
                    if y and abs(y/4-height)<tolerance:
                        return True
        return False

    def game(self, selected):
        candidates = [selected, selected/'romfs'] if selected else local_folders(self.home)
        for folder in candidates:
            if not folder or not folder.is_absolute() or str(folder).startswith('\\\\'):
                continue
            try:
                return folder, read_grid(folder,SKY,overview)
            except Exception:
                continue
        raise Problem('folder' if selected else 'missing')

    def generate(self, game, grid, reader, tmp):
        path = tmp/'sky.bin'
        with closing(SkySurvey(game,reader,self.tick)) as survey, path.open('xb') as f:
            dst = Bundle(f,SkyDirectory.magic)
            dst.put('h0',grid)
            pages = survey.heights(dst)
            counts = survey.islands(dst,pages)
            dst.finish(counts,hashlib.sha256(grid).hexdigest())
        self.tick('validate',96)
        directory = SkyDirectory(path)
        with path.open('rb') as f:
            for key in directory.records:
                self.check()
                directory.read(f,key)
        with self.lock:
            self.check()
            if not plain(self.path):
                raise Problem('disk')
            path.replace(self.path)
            self.directory = directory
