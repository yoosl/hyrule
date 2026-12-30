"""Build the optional open-top Depths terrain and static landmarks locally."""
from collections import defaultdict
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

from depths import UNDERGROUND, unpack_depths
from terrain import read_grid
from landscape_job import LandscapeJob, PACKAGE, Problem, plain
from map_icons import DICTIONARY, _archive, local_folders

if not getattr(sys, 'frozen', False):
    sys.path.append(str(Path(__file__).resolve().parents[1]/'tools/landscape'))
from scene_reader import scene

HEADER = struct.Struct('<4sQI32s')
MAGIC = b'HDU1'
PAGE = re.compile(r'TerrainArc/MinusField/6[0-9A-F]{8}\.hght\.ta\.zs')
SECTOR = re.compile(r'Banc/MinusField/(?:[A-J]-[1-8]|LargeDungeon/LargeDungeonFire)_(?:Static|Dynamic)\.bcett\.byml\.zs')
ACTORS = re.compile(
    r'MinusObj_(?:AssassinBase|Quarry|EnemySpot|BattleGround|Rock_|Eldin|Cliff|'
    r'GiantTree|HugeMaze|Mineru|Raumi|Ruin|StoneStorage|TooreroofRuins|UDSpot|Zonau_)'
    r'|FldObj_(?:MinusFieldCheckPoint_A_01|AmosStatue|WisemanStatue|BoneGiant|'
    r'Cliff|Rock|ZonauRuin|HugeMaze|DeathMtArtifact|SecretBaseMask|OpField_ZonauStatue)'
    r'|DgnObj_(?:Zonau_|Fire_|Train|RaumiLabo|LargeDungeon|LargeDgnZonau|DungeonLava|LavaFlow)'
    # The game spells the main Fire Temple mesh "Miuns", including in its model index.
    r'|MiunsObj_LargeDungeonFire_A_01'
    r'|SkyObj_(?:Firone|StoneHut|SmallHouse|Zonau|TruckRailBase|EnemyBase_Structure_Parts_A_(?:18|66))'
    r'|TwnObj_DemonStatue(?:Part)?_|AsbObj_Assassin')
# Excavate cubes are non-visual masks. The boss lava volume is an interior effect.
EXCLUDE = re.compile(r'^DgnObj_(?:Zonau_A_56|Fire_BossBattle_A_04)$|Far$|_Far_|WaterFall|_Hide_|AirWall|Invisible|Area|LavaLight|Switch|_LightShaft|LavaFall|Miasma|Moving|Barrier|Torch_|Shutter|Particle')
KEY = re.compile(r'(?:catalog|[mhsc]\d{1,5})')
MAX_RECORD = 32 << 20
# Only adjust bearing surfaces with a known floor datum. Large multi-level
# structures need a distinct footprint from small huts and lightroots.
LANDINGS = {
    'FldObj_MinusFieldCheckPoint_A_01': (13, 'foot'),
    'MinusObj_AssassinBase_A_02': (12, 'foot'),
    'MinusObj_Quarry_Abandoned_A_03': (26, 'mine'),
    'MinusObj_UDSpot_C_01': (80, 'arena'),
    'MinusObj_Zonau_SoulTemple_A_01': (40, 'temple'),
    'MinusObj_RaumiLabo_A_01': (36, 'factory'),
}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


class Bundle:
    """Offset table and independent compressed records, replaced as one file."""
    def __init__(self, f, magic=MAGIC):
        self.magic = magic
        self.file, self.records = f, {}
        f.write(bytes(HEADER.size))

    def put(self, key, raw):
        if not KEY.fullmatch(key) or key in self.records or not 0 < len(raw) <= MAX_RECORD:
            raise ValueError('Invalid detail record')
        data = zlib.compress(raw, 2)
        self.records[key] = (self.file.tell(), len(data), len(raw), hashlib.sha256(data).hexdigest())
        self.file.write(data)

    def finish(self, counts, source):
        offset = self.file.tell()
        index = encode([self.records, counts, source])
        self.file.write(index)
        self.file.seek(0)
        self.file.write(HEADER.pack(self.magic, offset, len(index), hashlib.sha256(index).digest()))


class Directory:
    """Only accept complete, sequential bundles. Verify a record before serving it."""
    magic = MAGIC

    def __init__(self, path):
        if not plain(path.parent) or not plain(path):
            raise ValueError('Invalid cache location')
        with path.open('rb') as f:
            magic, offset, length, digest = HEADER.unpack(f.read(HEADER.size))
            self.size = f.seek(0, 2)
            if magic != self.magic or offset + length != self.size or length > 2 << 20:
                raise ValueError('Invalid cache length')
            f.seek(offset)
            data = f.read(length)
        if hashlib.sha256(data).digest() != digest:
            raise ValueError('Invalid directory checksum')
        self.records, self.counts, self.source = json.loads(data)
        if not isinstance(self.source, str) or not re.fullmatch('[0-9a-f]{64}', self.source):
            raise ValueError('Invalid base map identity')
        self.revision = digest.hex()[:20]
        cursor = HEADER.size
        for key, (start, n, raw, signature) in self.records.items():
            if not (KEY.fullmatch(key) and start == cursor and 0 < n <= MAX_RECORD
                    and 0 < raw <= MAX_RECORD and re.fullmatch('[0-9a-f]{64}', signature)):
                raise ValueError('Invalid record')
            cursor += n
        if (cursor != offset or 'catalog' not in self.records or
                not isinstance(self.counts, dict) or not self.complete()
                or self.counts.get('cells') != sum(k.startswith('s') for k in self.records)
                or self.counts.get('models') != sum(k.startswith('m') and int(k[1:])%2==0 for k in self.records)):
            raise ValueError('Incomplete detail cache')

    def complete(self):
        return (self.counts.get('roots') == 120 and self.counts.get('pages') == 1280
                and all('h'+str(i) in self.records for i in range(1280)))

    def read(self, f, key):
        pos, n, raw, sha = self.records[key]
        f.seek(pos)
        data = f.read(n)
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError('Damaged detail record')
        reader = zlib.decompressobj()
        payload = reader.decompress(data, raw+1)
        if len(payload) != raw or not reader.eof or reader.unused_data:
            raise ValueError('Invalid compressed record')
        return payload


def support_decks(actors):
    """Restore the outer supports of roof slabs over baked terrain cutouts.

    Excavation masks do not supply a drawable wall. Use the same local Zonai
    pier that supports the mine roofs. Bind only to known decks and datums,
    leaving bridges and unrelated puzzle slabs alone.
    """
    if 'DgnObj_Zonau_A_64' not in actors:
        return 0
    bases = [(x,y,z,82) for x,y,z,*_ in actors.get('MinusObj_UDSpot_C_01', ())]
    bases += [(x,y,z,32) for x,y,z,*_ in actors.get('DgnObj_Zonau_CraftBase_A_02', ())]
    made = 0
    for x,y,z,rx,ry,rz,sx,sy,sz in actors.get('DgnObj_Zonau_A_09', ()):
        if (abs(math.sin(rx))+abs(math.sin(rz))>.001 or math.cos(rx-rz)<0
                or max(abs(s-1) for s in (sx,sy,sz))>.002):
            continue
        for bx,by,bz,radius in bases:
            dy = y-by
            if (x-bx)**2+(z-bz)**2 > radius**2 or not 12<dy<42:
                continue
            # Upper coliseum roofs sit on the intermediate gallery.
            bottom = by + (15 if radius==82 and dy>30 else 0)
            height = y-bottom
            depth = max(1, round(height/10))
            cos = math.cos(ry)*math.cos(rz)
            sin = math.sin(ry)
            for a,b in ((-7,-7),(-7,7),(7,-7),(7,7)):
                for i in range(depth):
                    actors['DgnObj_Zonau_A_64'].append(
                        [x+a*cos+b*sin, bottom+height*i/depth, z+b*cos-a*sin,
                         rx,ry,rz,.84,height/(10*depth),.84])
                    made += 1
            break
    return made


def ground_rocks(actors, grid):
    # In an open-top map, ceiling fragments otherwise hang above the mines.
    # Keep rocks touching a nearby floor or cliff, including scaled boulders.
    count = 0
    for name, rows in list(actors.items()):
        if not name.startswith('MinusObj_Rock_'):
            continue
        grounded = []
        for row in rows:
            x,y,z = row[:3]
            cell = int((x+6000)//10) + 1200*int((z+5000)//10)
            rim = max(struct.unpack_from('<h',grid,(cell+dx+dz)*2)[0]
                      for dx in (-1,0,1) for dz in (-1200,0,1200))/4
            if y <= rim+20*max(map(abs,row[6:]))+6:
                grounded.append(row)
            else:
                count += 1
        if grounded:
            actors[name] = grounded
        else:
            del actors[name]
    return count


class Survey:
    prefixes = ('Banc/MinusField/', 'Pack/Actor/', 'Model/', 'TerrainArc/MinusField/')

    def __init__(self, folder, reader, tick):
        import zstandard as zs
        path = folder/'index.json'
        if path.stat().st_size > 64 << 20:
            raise ValueError('Oversized index')
        self.index = {e['path']:(e['offset'],e['size']) for e in json.loads(path.read_bytes())['files']
                      if e['path'].startswith(self.prefixes)
                      or e['path'] == DICTIONARY[0]}
        self.models = {k.split('.')[1]:k for k in self.index if k.startswith('Model/') and k.endswith('.bfres.mc')}
        self.reader, self.tick, self.child = reader, tick, None
        self.zs, self.ds = zs, {0:zs.ZstdDecompressor()}
        self.fp = (folder/'romfs.bin').open('rb')
        try:
            for _, buf in _archive(self.read(DICTIONARY[0])):
                d = zs.ZstdCompressionDict(bytes(buf))
                self.ds[d.dict_id()] = zs.ZstdDecompressor(dict_data=d)
        except Exception:
            self.close()
            raise

    def close(self):
        self.fp.close()
        if self.child:
            try:
                self.child.stdin.close()
            except BrokenPipeError:
                pass
            try:
                self.child.wait(2)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
            self.child.stdout.close()

    def raw(self, key):
        pos, size = self.index[key]
        if not 0 < size <= 16 << 20 or pos < 0:
            raise ValueError('Invalid game file range')
        self.fp.seek(pos)
        data = self.fp.read(size)
        if len(data) != size:
            raise ValueError('Truncated game data')
        return data

    def read(self, key):
        raw = self.raw(key)
        info = self.zs.get_frame_parameters(raw)
        if info.content_size > 32 << 20 or info.window_size > 32 << 20:
            raise ValueError('Oversized scene')
        return self.ds[info.dict_id].decompress(raw, max_output_size=32<<20)

    def heights(self, dst):
        # Each close-up page has a 256x256 interior and two border rows
        # on each side. Keep its native deltas for decoding in the map worker.
        pages = {sum((((i+12)>>b&1)+2*((j+16)>>b&1))<<(2*b) for b in range(6)):40*j+i
                 for j in range(32) for i in range(40)}
        keys = sorted((k for k in self.index if PAGE.fullmatch(k)), key=self.index.get)
        if len(keys) != 320:
            raise ValueError('Incomplete height archive')
        for i, key in enumerate(keys):
            self.tick('deepFloor', 10+i*20//len(keys))
            for name, data in _archive(self.read(key)):
                if not re.fullmatch(rb'56[0-9A-F]{8}\.hght', name) or len(data) < 135200:
                    raise ValueError('Unexpected height page')
                number = pages.pop(int(name[2:10],16))
                dst.put('h'+str(number), data[:135200])
        if pages:
            raise ValueError('Missing height page')

    def placements(self):
        sectors = [k for k in self.index if SECTOR.fullmatch(k)]
        if len(sectors) < 162:
            raise ValueError('Missing scene')
        aliases, children, found, seen = {}, [], defaultdict(list), set()

        def resolve(name):
            if name in self.models:
                return name
            if name not in aliases:
                pack, refs = 'Pack/Actor/'+name+'.pack.zs', set()
                if pack in self.index:
                    for tag, data in _archive(self.read(pack)):
                        if tag.startswith(b'Component/ModelInfo/'):
                            model = scene(bytes(data)).get('FmdbName')
                            if model in self.models and ACTORS.match(model):
                                refs.add(model)
                aliases[name] = refs.pop() if len(refs)==1 else None
            return aliases[name]

        def collect(key, parent):
            data = self.read(key)
            if not any(p in data for p in (b'MinusObj_',b'MiunsObj_',b'FldObj_',b'DgnObj_',b'SkyObj_',b'MergedActor',
                                           b'TwnObj_DemonStatue',b'AsbObj_Assassin')):
                return
            for a in scene(data).get('Actors', []):
                name = a['Gyaml']
                if 'Translate' not in a:
                    continue
                t = [v+d for v,d in zip(parent, a['Translate'])]
                if name.startswith('MergedActor'):
                    child = a.get('Dynamic',{}).get('BancPath','')+'.zs'
                    if child in self.index and child.startswith('Banc/MinusField/'):
                        children.append((self.index[child][0], child, t))
                    continue
                if not ACTORS.match(name) or EXCLUDE.search(name):
                    continue
                model = resolve(name)
                if not model:
                    continue
                t[1] -= 106
                row = t + (a.get('Rotate') or [0]*3) + (a.get('Scale') or [1]*3)
                if (len(row)!=9 or not all(map(math.isfinite,row)) or not -1420 < t[1] < -90
                        or not -5000 <= t[0] < 5000 or not -4000 <= t[2] < 4000
                        or not all(.0001 < abs(q) <= 64 for q in row[6:])):
                    continue
                stamp = (model, *(round(v,4) for v in row))
                if stamp not in seen:
                    found[model].append(row)
                    seen.add(stamp)

        for i,k in enumerate(sectors):
            self.tick('deepSurvey',30+i*5//len(sectors))
            collect(k, [0]*3)
        for depth in range(4):
            if not children:
                break
            queue, children = sorted(children), []
            if len(queue)>120000:
                raise ValueError('Unexpected sector count')
            for i,(_,k,t) in enumerate(queue):
                if not i%128:
                    self.tick('deepSurvey',35+i*26//len(queue))
                collect(k,t)
        if children:
            raise ValueError('Nested scene limit')
        return found

    def mesh(self, name, quality):
        if not self.child:
            # ReadMesh belongs to the existing verified offline tool package.
            env = dict(os.environ, PATH=str(Path(os.environ['SystemRoot'])/'System32'))
            self.child = subprocess.Popen([self.reader], cwd=self.reader.parent, env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)
        proc, data = self.child, self.raw(self.models[name])
        proc.stdin.write(struct.pack('<IB', len(data), 128+quality)+data)
        proc.stdin.flush()
        size, = struct.unpack('<I', proc.stdout.read(4))
        if size > MAX_RECORD:
            raise ValueError('Unexpected mesh size')
        buf = proc.stdout.read(size)
        if len(buf)!=size:
            raise ValueError('Truncated mesh')
        at, count = 0, 0
        lo, hi = [math.inf]*3, [-math.inf]*3
        while at<size:
            n, = struct.unpack_from('<I', buf, at)
            if n>2048:
                raise ValueError('Material name too long')
            at += n+4
            vertices, = struct.unpack_from('<I', buf, at)
            at += 4
            end = at+vertices*16
            if end>size or vertices%3:
                raise ValueError('Invalid triangles')
            count += vertices//3
            if quality == 0:
                for x,y,z in struct.iter_unpack('<fff4x', memoryview(buf)[at:end]):
                    if not (-2048<x<2048 and -2048<y<2048 and -2048<z<2048):
                        raise ValueError('Invalid model bounds')
                    if x < lo[0]:lo[0] = x
                    if x > hi[0]:hi[0] = x
                    if y < lo[1]:lo[1] = y
                    if y > hi[1]:hi[1] = y
                    if z < lo[2]:lo[2] = z
                    if z > hi[2]:hi[2] = z
            at = end
        return buf, count, lo+hi

    def buildings(self, dst, actors):
        catalog, zones, anchors = [], defaultdict(list), []
        roots = statues = camps = 0
        names = sorted(actors)
        for index, name in enumerate(names):
            self.tick('deepModels', 61+index*34//len(names))
            fine, n, bounds = self.mesh(name, 0)
            if not n:
                continue
            model = len(catalog)
            far, m, _ = self.mesh(name, 3)
            dst.put('m'+str(model*2),fine)
            if m and m<n:
                dst.put('m'+str(model*2+1),far)
            else:
                m = 0
            catalog.append([name,n,m,*[round(x,3) for x in bounds]])
            for row in actors[name]:
                x,y,z = row[:3]
                key = int((x+5000)//400)+25*int((z+4000)//400)
                zones[key].append([model,*row])
                if name in LANDINGS:
                    radius, profile = LANDINGS[name]
                    anchors.append([round(x,3),round(y,3),round(z,3),radius,profile])
                roots += name=='FldObj_MinusFieldCheckPoint_A_01'
                statues += name=='FldObj_AmosStatue_A_01'
                camps += name=='MinusObj_AssassinBase_A_02'
        if roots!=120 or statues<6 or not camps or len(catalog)<150:
            raise ValueError(('Insufficient landmark coverage',roots,statues,camps,len(catalog)))
        directories = []
        # Include a conservative bounding box for each cell. A rail or roof
        # can be visible when its origin is several hundred metres offscreen.
        for key, rows in sorted(zones.items()):
            low, high = [math.inf]*3, [-math.inf]*3
            buf = bytearray()
            for row in rows:
                box = catalog[row[0]][3:]
                extent = math.hypot(*(max(abs(box[i]),abs(box[i+3]))*row[i+7] for i in range(3)))
                for j in range(3):
                    low[j] = min(low[j],math.floor(row[j+1]-extent))
                    high[j] = max(high[j],math.ceil(row[j+1]+extent))
                buf.extend(struct.pack('<I9f',*row))
            directories.append([key,len(rows),*low,*high])
            dst.put('s'+str(key),buf)
        dst.put('catalog',encode([catalog,directories,anchors]))
        return dict(cells=len(zones), models=len(catalog), objects=sum(map(len,zones.values())),
                    roots=roots, statues=statues, camps=camps, pages=1280)


class MeshJob(LandscapeJob):
    """Shared worker installation, cache lifetime and cancellation for local scenes."""
    def __init__(self, home, data):
        super().__init__(None, home, data)
        self.path = self.store/self.filename
        self.directory = None
        if self.path.is_file():
            try:
                self.directory = self.reader_class(self.path)
            except Exception:
                self.issue = 'invalid'

    def compatible(self):
        return True

    def status(self):
        with self.lock:
            d = self.directory
            mismatch = d and not self.compatible()
            return dict(ready=bool(d), busy=self.busy, stage=self.stage, percent=self.percent,
                        issue=self.issue or ('invalid' if mismatch and not self.busy else ''),
                        cached=(self.store/PACKAGE).is_file(),
                        version=d.revision if d and not mismatch else '', size=d.size if d else 0,
                        counts=d.counts if d else {})

    def command(self, payload, choose):
        if payload == {'action':'clear'}:
            with self.lock:
                if not self.busy:
                    try:
                        if not plain(self.store) or not plain(self.path):
                            raise OSError()
                        self.path.unlink(missing_ok=True)
                        self.stage, self.issue, self.percent = 'idle', '', 0
                        self.directory = None
                    except OSError:
                        self.issue = 'disk'
                return self.status()
        return super().command(payload,choose)

    def read(self, revision, key):
        with self.lock:
            d = self.directory
            if (not d or revision!=d.revision or key not in d.records
                    or not self.compatible() or not plain(self.store) or not plain(self.path)):
                return None
            try:
                with self.path.open('rb') as f:
                    return d.read(f,key)
            except (ValueError,OSError,zlib.error):
                self.issue = 'invalid'
                return None

    def run(self, selected, offline):
        issue = ''
        try:
            game, grid = self.game(selected)
            self.check()
            self.store.mkdir(exist_ok=True)
            if not plain(self.store) or shutil.disk_usage(self.store).free < 640 << 20:
                raise Problem('disk')
            with tempfile.TemporaryDirectory(dir=self.store,prefix=self.prefix,ignore_cleanup_errors=True) as job:
                tmp = Path(job)
                reader = self.tools(tmp,offline).with_name('ReadMesh.exe')
                self.generate(game,grid,reader,tmp)
        except Problem as exc:
            issue = str(exc)
        except OSError:
            issue = 'disk'
        except Exception:
            issue = 'invalid'
        finally:
            with self.lock:
                self.busy, self.issue = False, issue
                self.stage, self.percent = ('idle',0) if issue else ('done',100)


class UnderworldJob(MeshJob):
    prefix = 'depths-'
    filename = 'depths-detail-v1.bin'
    reader_class = Directory

    def __init__(self, home, data, depths):
        super().__init__(home, data)
        self.depths = depths
        self._grid = self._identity = None

    def compatible(self):
        # A different installation can be selected for the base survey.
        # Bytes are immutable, so hash once when the grid object changes.
        grid = self.depths.get()
        if self._grid is not grid:
            self._grid = grid
            self._identity = hashlib.sha256(grid).hexdigest() if grid is not None else None
        return self._identity is None or self.directory.source == self._identity

    def game(self, selected):
        candidates = ([selected,selected/'romfs'] if selected else
                      [self.depths.source,*local_folders(self.home)])
        for folder in candidates:
            if not folder or not folder.is_absolute() or str(folder).startswith('\\\\'):
                continue
            try:
                if (folder/'romfs.bin').is_file() and (folder/'index.json').is_file():
                    return folder, read_grid(folder,UNDERGROUND,unpack_depths)
            except Exception:
                continue
        raise Problem('folder' if selected else 'missing')

    def generate(self, game, grid, reader, tmp):
        path = tmp/'detail.bin'
        with closing(Survey(game,reader,self.tick)) as survey, path.open('xb') as f:
            dst = Bundle(f)
            survey.heights(dst)
            actors = survey.placements()
            removed = ground_rocks(actors, grid)
            supports = support_decks(actors)
            counts = survey.buildings(dst,actors)
            counts.update(supports=supports, excludedRocks=removed)
            dst.finish(counts,hashlib.sha256(grid).hexdigest())
        self.tick('validate',96)
        d = Directory(path)
        with path.open('rb') as f:
            for key in d.records:
                self.check()
                d.read(f,key)
        with self.lock, self.depths.lock:
            self.check()
            if not plain(self.path):
                raise Problem('disk')
            self.depths.load()
            if self.depths.grid!=grid or not self.depths.saved:
                self.depths.save(grid)
            self.depths.grid, self.depths.source, self.depths.saved = grid, game, True
            path.replace(self.path)
            self.directory = d
