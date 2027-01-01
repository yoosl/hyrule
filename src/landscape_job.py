"""Player-owned 3D map cache. Only the pinned, data-free worker is downloaded."""
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.request import build_opener, Request
import zipfile

from building_tiles import BuildingTiles, DISTRICTS
from ground_tiles import GroundTiles, TILE_BYTES
from map_icons import local_folders
from terrain import Surface, read_surface
from update_sources import Direct

PACKAGE = 'hyrule-3d-tools-v1.zip'
URL = 'https://github.com/yoosl/hyrule/releases/download/v1.4.5/' + PACKAGE
SIZE = 58126263
SHA256 = '9da771b29b82ede309d95fe48a02189a2a00362de82e8a07104c058304f85c76'
NAMES = ('castle', 'village', 'peaks', *DISTRICTS)
STAGES = {'surface','survey','buildings','regions','ground','cliffs','shafts'}


class Problem(Exception):
    pass


def plain(path):
    return not path.is_symlink() and not path.is_junction()


def fingerprint(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def current(store):
    try:
        marker = store/'current'
        if not (plain(store) and plain(marker)) or marker.stat().st_size != 32:
            return
        key = marker.read_text('ascii')
        if re.fullmatch('[a-f0-9]{32}', key) and plain(store/key) and plain(store/key/'.landscape'):
            return store/key
    except (OSError, ValueError):
        pass


class Snapshot:
    def __init__(self, home, root, generated=False):
        self.surface = Surface(home)
        folder = root/'.landscape'
        self.regions = {}
        for name in NAMES:
            path = folder/(name+'.bin')
            try:
                if plain(path) and path.is_file() and 8 < path.stat().st_size <= 24 << 20:
                    self.regions[name] = path
            except OSError:
                pass
        self.buildings = BuildingTiles(root)
        self.ground = GroundTiles(root)
        self.complete = (len(self.regions) == len(NAMES) and len(self.ground.cells) == 750 and
                         bool(self.ground.cliffs and self.ground.mouths and self.buildings.cells))
        if generated:
            grid = folder/'surface.bin'
            if not self.complete or not plain(grid) or grid.stat().st_size != 2400000:
                raise Problem('invalid')
            self.surface.data = grid.read_bytes()
            stamp = root/'grid.sha256'
            if (not plain(stamp) or stamp.stat().st_size != 64 or
                    hashlib.sha256(self.surface.data).hexdigest() != stamp.read_text('ascii')):
                raise Problem('invalid')
        if self.complete and not self.ground.stonegrove:
            from stonegrove import GroveCache
            data = root.parent.parent if generated else root
            self.ground.supplement = GroveCache(data, folder, self.surface)

    def validate(self, check):
        # Exercise the very same bounded readers as the map before committing.
        for path in self.regions.values():
            with path.open('rb') as stream:
                if stream.read(4) != b'HYL1':
                    raise Problem('invalid')
        for key in self.buildings.paths:
            check()
            if not self.buildings.get(key):
                raise Problem('invalid')
        for idx in self.ground.cells:
            check()
            tile = self.ground.surface(str(idx))
            if not tile or (idx in self.ground.cliffs and len(tile) <= TILE_BYTES):
                raise Problem('invalid')


def load_snapshot(home, data):
    root = current(data/'.landscape-local')
    if root:
        try:
            return Snapshot(home, root, True)
        except (OSError, ValueError, Problem):
            pass
    return Snapshot(home, data)  # Pre-1.4.5 manually generated files.


def game_folder(home, selected):
    folders = (selected, selected/'romfs') if selected else local_folders(home)
    for folder in folders:
        if not folder.is_absolute() or str(folder).startswith('\\\\'):
            continue
        try:
            # Verify a complete surface before any network request. Never
            # pass an arbitrary directory or a browser-supplied path to a worker.
            if (folder/'romfs.bin').is_file() and (folder/'index.json').is_file():
                grid = read_surface(folder)
                return folder, hashlib.sha256(grid).hexdigest()
        except Exception:
            continue
    raise Problem('folder' if selected else 'missing')


def receive(stream, target, tick):
    with target.open('xb') as dest:
        digest = hashlib.sha256()
        total = 0
        while block := stream.read(256 << 10):
            total += len(block)
            if total > SIZE:
                raise Problem('integrity')
            tick('download', 1 + 7*total//SIZE)
            dest.write(block)
            digest.update(block)
    if total != SIZE or digest.hexdigest() != SHA256:
        raise Problem('integrity')


def unpack(archive, directory, check, *, reader_only=False):
    # Keep the same handle from verification through extraction. Run only a
    # fresh copy, never a loose executable left next to the application.
    with archive.open('rb') as stream:
        if os.fstat(stream.fileno()).st_size != SIZE or hashlib.file_digest(stream, 'sha256').hexdigest() != SHA256:
            raise Problem('integrity')
        stream.seek(0)
        with zipfile.ZipFile(stream) as bundle:
            if sum(i.file_size for i in bundle.infolist()) > 256 << 20:
                raise Problem('integrity')
            for info in bundle.infolist():
                check()
                key = info.filename
                if (not key or key != info.orig_filename or '\\' in key or ':' in key or key.startswith('/') or
                        any(p in ('', '.', '..') or p.endswith(('.', ' ')) for p in key.split('/'))):
                    raise Problem('integrity')
                # Notices and reader sources stay in the cached ZIP. Extract
                # only the runtime so long install paths also work on Windows.
                if key.startswith(('licenses/', 'reader-source/')):
                    continue
                if reader_only and key not in ('ReadMesh.exe', 'libzstd.dll'):
                    continue
                target = directory/key
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as src, target.open('xb') as out:
                    shutil.copyfileobj(src, out)


class LandscapeJob:
    def __init__(self, assets, home, data):
        self.assets, self.home = assets, home
        self.store = data/'.landscape-local'
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.thread = self.source = None
        self.stage, self.percent, self.issue = 'idle', 0, ''
        self.busy = False

    def status(self):
        with self.lock:
            return dict(busy=self.busy, stage=self.stage, percent=self.percent,
                        issue=self.issue, ready=self.assets.landscape.complete,
                        cached=(self.store/PACKAGE).is_file())

    def command(self, payload, choose):
        if not isinstance(payload, dict) or set(payload) != {'action'}:
            raise ValueError()
        action = payload['action']
        if action not in ('status', 'start', 'cancel', 'folder', 'offline'):
            raise ValueError()
        with self.lock:
            if action == 'cancel' and self.busy:
                self.stop.set()
            if action in ('status', 'cancel') or self.busy:
                return self.status()
        archive = None
        if action in ('folder', 'offline'):
            picked = choose('folder' if action == 'folder' else 'zip', self.source or self.home)
            if not picked:
                return self.status()
            if action == 'offline':
                archive = Path(picked)
        with self.lock:
            if not self.busy:
                if action == 'folder':
                    self.source = Path(picked)
                self.stop.clear()
                self.busy, self.stage, self.percent, self.issue = True, 'check', 0, ''
                self.thread = threading.Thread(target=self.run, args=(self.source, archive),
                                               name='landscape', daemon=True)
                self.thread.start()
            return self.status()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(3)

    def check(self):
        if self.stop.is_set():
            raise Problem('cancelled')

    def tick(self, stage, percent):
        self.check()
        with self.lock:
            self.stage, self.percent = stage, percent

    def obtain(self, tmp, offline, *, force=False):
        archive = self.store/PACKAGE
        if not plain(archive):
            raise Problem('disk')
        if force or offline or not archive.is_file() or archive.stat().st_size != SIZE or fingerprint(archive) != SHA256:
            part = tmp/'download'
            if offline:
                with offline.open('rb') as src:
                    receive(src, part, self.tick)
            else:
                self.tick('download', 1)
                try:
                    req = Request(URL, headers={'User-Agent':'HyruleAtlas/3D', 'Accept-Encoding':'identity'})
                    with build_opener(Direct(True)).open(req, timeout=15) as response:
                        if response.status != 200:
                            raise Problem('network')
                        receive(response, part, self.tick)
                except Problem:
                    raise
                except Exception as exc:
                    self.check()
                    if isinstance(exc, OSError) and exc.errno in (13, 28):
                        raise Problem('disk') from exc
                    raise Problem('network') from exc
            self.check()
            part.replace(archive)
        return archive

    def tools(self, tmp, offline):
        archive = self.obtain(tmp, offline)
        self.tick('unpack', 9)
        tools = tmp/'tools'
        unpack(archive, tools, self.check)
        return tools/'Landscape.exe'

    def build(self, exe, game, tmp):
        self.tick('surface', 10)
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
        # The worker includes its own runtime and DLLs. Its output and any
        # diagnostic text stay inside this private temporary directory.
        env['PATH'] = str(Path(os.environ['SystemRoot'])/'System32')
        log = tmp/'worker.log'
        with log.open('wb') as out, subprocess.Popen(
                [exe, game, tmp, *self.assets.stripes], env=env, cwd=exe.parent,
                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW) as child:
            try:
                with log.open('rb') as progress:
                    while child.poll() is None:
                        self.check()
                        for line in progress:
                            parts = line.split()
                            if len(parts) == 3 and parts[0] == b'@progress':
                                stage = parts[1].decode('ascii')
                                if stage in STAGES and parts[2].isdigit():
                                    self.tick(stage, min(96, int(parts[2])))
                        self.stop.wait(.25)
                if child.returncode:
                    raise Problem('incompatible')
                # The pinned v1 worker predates the Stonegrove actor family.
                # Use the selected ROM here, even if it isn't auto-discoverable.
                if not GroundTiles(tmp).stonegrove:
                    from stonegrove import prepare
                    self.check()
                    prepare(tmp/'.landscape', game, exe.with_name('ReadMesh.exe'))
                    self.check()
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
                # ReadMesh exits on pipe EOF. Windows may hold its executable
                # and DLLs briefly after the parent has already stopped.
                for _ in range(40):
                    try:
                        shutil.rmtree(exe.parent)
                        break
                    except FileNotFoundError:
                        break
                    except PermissionError:
                        time.sleep(.05)

    def run(self, selected, offline):
        result = ''
        try:
            game, digest = game_folder(self.home, selected)
            self.check()
            self.store.mkdir(exist_ok=True)
            if not plain(self.store) or shutil.disk_usage(self.store).free < 1200 << 20:
                raise Problem('disk')
            with tempfile.TemporaryDirectory(dir=self.store, prefix='job-', ignore_cleanup_errors=True) as job:
                tmp = Path(job)
                self.build(self.tools(tmp, offline), game, tmp)
                self.tick('validate', 98)
                (tmp/'grid.sha256').write_text(digest, 'ascii')
                Snapshot(self.home, tmp, True).validate(self.check)
                self.publish(tmp)
        except Problem as exc:
            result = str(exc)
        except OSError:
            result = 'disk'
        except Exception:
            result = 'invalid'
        finally:
            with self.lock:
                self.busy, self.issue = False, result
                self.stage, self.percent = ('idle', 0) if result else ('done', 100)

    def publish(self, tmp):
        old = current(self.store)
        dest = self.store/secrets.token_hex(16)
        dest.mkdir()
        try:
            (tmp/'.landscape').rename(dest/'.landscape')
            (tmp/'grid.sha256').rename(dest/'grid.sha256')
            snapshot = Snapshot(self.home, dest, True)
            marker = tmp/'current'
            marker.write_text(dest.name, 'ascii')
            with self.lock:
                self.check()
                marker.replace(self.store/'current')
                self.assets.set_landscape(snapshot)
        except Exception:
            if current(self.store) != dest:
                shutil.rmtree(dest, ignore_errors=True)
            raise
        # Never delete legacy caches or unrelated directories.
        if old and (old/'grid.sha256').is_file():
            shutil.rmtree(old/'.landscape', ignore_errors=True)
            try:
                (old/'grid.sha256').unlink()
                old.rmdir()
            except OSError:
                pass
