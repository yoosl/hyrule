"""Supplement old HCR1 rock pages with the player's Stonegrove pillars and caps."""
from contextlib import closing
import hashlib
import math
from pathlib import Path
import struct
import tempfile
import threading

from landscape_job import PACKAGE, fingerprint, plain, unpack
from map_icons import local_folders
from terrain import read_surface
from underworld import Bundle, Directory, Survey, scene

MAGIC = b'HSG1'
CACHE = 'stonegrove-v1.bin'
CELLS = frozenset((96, 127, 128, 129, 157, 158, 159, 184, 218))
SECTORS = tuple('Banc/MainField/'+sector+'_Static.bcett.byml.zs'
                for sector in ('A-2', 'B-1', 'B-2', 'C-1', 'C-2'))
MODELS = ('Obj_IcicleMountain_A_L_02', 'Obj_IcicleMountain_A_L_03',
          'Obj_IcicleMountainCover_A_01', 'Obj_IcicleMountainCover_A_02')
SIDE = 400*32


def _prototype(game, name):
    # Survey.mesh validates the reader's record lengths and vertex bounds.
    buf, count, _ = game.mesh(name, 0)
    if not 0 < count <= 6000:
        raise ValueError('Unexpected pillar model size')
    vertices, triangles, pos = {}, [], 0
    while pos < len(buf):
        length, = struct.unpack_from('<I', buf, pos)
        pos += 4
        material = buf[pos:pos+length].lower()
        pos += length
        n, = struct.unpack_from('<I', buf, pos)
        pos += 4
        end = pos+16*n
        if b'seal' not in material:  # coplanar snow decals
            points = struct.iter_unpack('<fffbbbB', memoryview(buf)[pos:end])
            ids = [vertices.setdefault(p, len(vertices)) for p in points]
            triangles.extend(zip(ids[::3], ids[1::3], ids[2::3]))
        pos = end
    if not triangles:
        raise ValueError('Missing pillar surface')
    return vertices, triangles


def _transform(vertices, actor):
    x, y, z = actor['Translate']
    scale = actor.get('Scale') or (1, 1, 1)
    if not (-4500 < x < -1800 and 0 < y < 900 and -3800 < z < -1800 and
            all(.01 <= s <= 4 for s in scale)):
        raise ValueError('Invalid pillar placement')
    sx, sy, sz = scale
    # Extrinsic XYZ Euler rotation, matching the offline cliff builder.
    rot = actor.get('Rotate') or (0, 0, 0)
    a, b, c = map(math.cos, rot)
    d, e, f = map(math.sin, rot)
    def rotate(u, v, w):
        v, w = a*v-d*w, d*v+a*w
        u, w = b*u+e*w, b*w-e*u
        return c*u-f*v, f*u+c*v, w

    out = []
    for px, py, pz, nx, ny, nz, ao in vertices:
        dx, dy, dz = rotate(px*sx, py*sy, pz*sz)
        nx, ny, nz = rotate(nx/sx, ny/sy, nz/sz)
        length = max(.01, math.hypot(nx, ny, nz))
        diffuse = (-.615*nx+.648*ny-.45*nz)/length
        light = round(128*(.82+.45*diffuse)*(.71+.29*ao/255))
        shade = round(127*abs(ny)/length)*256+light
        out.append((round((x+5995+dx)*32), round((z+4995+dz)*32), round((y-106+dy)*32), shade))
    return out


def _pack(cell, refs, indices):
    x, z = cell%30*SIDE, cell//30*SIDE
    page = bytearray(struct.pack('<4sII', b'HCR1', len(refs), len(indices)//12))
    for u, v, h, shade in refs:
        page.extend(struct.pack('<4h', u-x, v-z, h, shade))
    page.extend(indices)
    return bytes(page)


def build(folder, reader):
    """Return uncompressed supplemental pages. Never edit the existing survey."""
    class Grove(Survey):
        prefixes = SECTORS + ('Model/Obj_IcicleMountain_A.',)

    meshes, actors = {}, []
    with closing(Grove(folder, reader, None)) as game:
        for sector in SECTORS:
            for actor in scene(game.read(sector)).get('Actors', []):
                name = actor['Gyaml']
                if name in MODELS:
                    actors.append(actor)
                    if len(actors) > 100:
                        raise ValueError('Too many pillars')
        for name in MODELS:
            meshes[name] = _prototype(game, name)

    # Assign whole triangles using their quantized centroid. Vertices shared
    # across two pages retain exactly the same world-space coordinates.
    pages = {cell: ({}, bytearray()) for cell in CELLS}
    for actor in actors:
        vertices, triangles = meshes[actor['Gyaml']]
        points = _transform(vertices, actor)
        for i, j, k in triangles:
            a, b, c = points[i], points[j], points[k]
            x, z, h = (a[0], b[0], c[0]), (a[1], b[1], c[1]), (a[2], b[2], c[2])
            span = max(max(x)-min(x), max(z)-min(z), max(h)-min(h))
            if span < 4 or span >= 550*32 or min(h) <= -512*32 or max(h) >= 960*32 or max(h) <= -110*32:
                continue
            cell = sum(x)//(3*SIDE)+30*(sum(z)//(3*SIDE))
            if cell not in pages:
                raise ValueError('Unexpected pillar cell')
            refs, indices = pages[cell]
            indices.extend(struct.pack('<III', refs.setdefault(a, len(refs)),
                                       refs.setdefault(b, len(refs)), refs.setdefault(c, len(refs))))
    if any(not refs for refs, _ in pages.values()):
        raise ValueError('Incomplete pillar survey')
    return {cell: _pack(cell, *page) for cell, page in pages.items()}


class GroveIndex(Directory):
    magic = MAGIC

    def complete(self):
        return (set(self.records) == {'catalog', *('s'+str(c) for c in CELLS)}
                and sum(r[2] for r in self.records.values()) <= 16 << 20)


def _save(path, source, pages):
    if not plain(path.parent) or not plain(path):
        return
    if path.exists():
        # A manually installed map may include unrelated user files.
        with path.open('rb') as stream:
            if stream.read(4) != MAGIC:
                return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete_on_close=False) as f:
        bundle = Bundle(f, MAGIC)
        bundle.put('catalog', b'[]')
        for cell, raw in pages.items():
            bundle.put('s'+str(cell), raw)
        bundle.finish(dict(cells=len(pages), models=0), source)
        f.close()
        Path(f.name).replace(path)


def prepare(folder, game, reader):
    """Extend a fresh legacy worker build while its verified reader is available."""
    try:
        _save(folder/CACHE, fingerprint(folder/'surface.bin'), build(game, reader))
    except Exception:
        # An unsupported game revision must not invalidate the rest of the map.
        return False
    return True


class GroveCache:
    """Lazy, per-snapshot upgrade. Only affected tile requests share this lock."""
    def __init__(self, data, folder, surface):
        self.archive = data/'.landscape-local'/PACKAGE
        self.path, self.surface = folder/CACHE, surface
        self.pages = None
        self.attempt = None
        self.lock = threading.Lock()

    def __call__(self, cell):
        if cell not in CELLS:
            return
        with self.lock:
            if not self.pages:
                # Retry after a tool import or replacement in the same session.
                try:
                    stat = self.archive.stat()
                    tools = (stat.st_size, stat.st_mtime_ns)
                except OSError:
                    tools = None
                if self.pages is not None and tools == self.attempt:
                    return
                self.attempt = tools
                try:
                    self.pages = self.load()
                except Exception:
                    self.pages = {}  # Keep the original page if extraction fails.
            return self.pages.get(cell)

    def load(self):
        grid = self.surface.get()
        if not grid:
            return {}
        source = hashlib.sha256(grid).hexdigest()
        try:
            index = GroveIndex(self.path)
            if index.source == source:
                with self.path.open('rb') as stream:
                    return {c: index.read(stream, 's'+str(c)) for c in CELLS}
        except Exception:
            pass  # Missing, partial or stale cache. Never fetch tools here.
        if not (plain(self.archive.parent) and plain(self.archive) and self.archive.is_file()):
            return {}
        for game in local_folders(self.surface.home):
            try:
                if read_surface(game) != grid:
                    continue
            except Exception:
                continue
            with tempfile.TemporaryDirectory(prefix='hyrule-rock-', ignore_cleanup_errors=True) as temp:
                unpack(self.archive, Path(temp), lambda: None, reader_only=True)
                pages = build(game, Path(temp)/'ReadMesh.exe')
            try:
                _save(self.path, source, pages)
            except OSError:
                pass  # Read-only installation: keep the pages in memory.
            return pages
        return {}
