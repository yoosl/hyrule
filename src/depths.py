"""Small independent Depths survey. Only read local game data on demand."""
from array import array
import hashlib
import math
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
from threading import Lock

from map_icons import local_folders
from terrain import ENTRY, HEADER, SIZE, read_grid

UNDERGROUND = re.compile(ENTRY.pattern.replace(b'G_', b'U_'))
MAGIC = b'HYD1'
EMPTY = -32768
BYTES = 1200 * 1000 * 2


def unpack_depths(blocks):
    # The outer ring and inaccessible areas have no floor sample. The UI
    # height map is in world metres. Match the atlas datum and keep holes.
    grid = array('h', [EMPTY]) * 1200000
    count = 0
    for x, y, data in blocks:
        if len(data) != SIZE or not data.startswith(HEADER):
            raise ValueError('Invalid Depths height tile')
        start = y * 120000 + x * 100
        for row in range(100):
            pos = 16 + 800 * row
            for i, (height, flag) in enumerate(struct.iter_unpack('<ff', data[pos:pos+800])):
                if flag not in (0, 1) or not math.isfinite(height):
                    raise ValueError('Invalid Depths sample')
                altitude = height - 106
                # Isolated samples of the much deeper castle shaft do not
                # belong to this floor. Never fill them with sea level.
                if flag and -1500 <= altitude <= -120:
                    grid[start + i] = round(altitude * 4)
                    count += 1
            start += 1200
    if not 500000 <= count <= 800000:
        raise ValueError('Unsupported Depths coverage')
    if sys.byteorder != 'little':
        grid.byteswap()
    return grid.tobytes()


class Depths:
    def __init__(self, home, data):
        self.home = home
        self.file = data / '.landscape-local' / 'depths-v1.bin'
        self.lock = Lock()
        self.source = self.grid = None
        self.saved = False

    def safe(self):
        return all(not p.is_symlink() and not p.is_junction()
                   for p in (self.file.parent, self.file))

    def load(self):
        if self.grid is not None:
            return
        try:
            if not self.safe() or self.file.stat().st_size != BYTES + 36:
                return
            with self.file.open('rb') as f:
                header, raw = f.read(36), f.read(BYTES + 1)
            if len(raw) == BYTES and header == MAGIC + hashlib.sha256(raw).digest():
                self.grid, self.saved = raw, True
        except OSError:
            pass

    def get(self):
        with self.lock:
            self.load()
            return self.grid

    def save(self, grid):
        if not self.safe():
            raise OSError('Unsafe terrain cache')
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.file.parent, delete=False) as f:
                tmp = Path(f.name)
                f.write(MAGIC + hashlib.sha256(grid).digest())
                f.write(grid)
            os.replace(tmp, self.file)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def status(self, issue=''):
        return dict(ready=self.grid is not None, saved=self.saved, issue=issue)

    def command(self, payload, choose):
        if not isinstance(payload, dict) or set(payload) != {'action'}:
            raise ValueError()
        action = payload['action']
        if action not in ('status', 'open', 'rebuild', 'folder', 'clear'):
            raise ValueError()
        selected = None
        if action == 'folder':
            choice = choose('folder', self.source or self.home)
            if choice:
                selected = Path(choice)
            else:
                action = 'status'
        with self.lock:
            self.load()
            if action == 'status' or (action == 'open' and self.grid is not None):
                return self.status()
            if action == 'clear':
                try:
                    if not self.safe():
                        return self.status('disk')
                    self.file.unlink(missing_ok=True)
                except OSError:
                    return self.status('disk')
                self.grid, self.saved = None, False
                return self.status()
            candidates = ([selected, selected/'romfs'] if selected else
                          [self.source, *local_folders(self.home)])
            issue = 'folder' if selected else 'missing'
            for folder in dict.fromkeys(candidates):
                if not folder or not folder.is_absolute() or str(folder).startswith('\\\\'):
                    continue
                try:
                    if not (folder/'romfs.bin').is_file() or not (folder/'index.json').is_file():
                        continue
                    grid = read_grid(folder, UNDERGROUND, unpack_depths)
                except Exception:
                    issue = 'incompatible'
                    continue
                try:
                    self.save(grid)
                except OSError:
                    # Keep a previously validated cache intact. Read-only
                    # installations can still use the terrain in memory.
                    if self.grid is None:
                        self.grid = grid
                    return dict(self.status('disk'), changed=self.grid is grid)
                self.grid, self.source, self.saved = grid, folder, True
                return dict(self.status(), changed=True)
            return self.status(issue)
