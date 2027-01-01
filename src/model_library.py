"""Management of optional 3D resources, separate from the signed 2D atlas."""
from contextlib import suppress
from pathlib import Path
import shutil
import tempfile
import threading

from building_tiles import BuildingTiles
from ground_tiles import GroundTiles
from sky import SkyJob
from stonegrove import CACHE as GROVE_CACHE, MAGIC as GROVE_MAGIC
from landscape_job import (LandscapeJob, NAMES, PACKAGE, Problem, SHA256, SIZE,
                           current, fingerprint, load_snapshot, plain)


def local_size(path):
    try:
        if plain(path.parent) and plain(path) and path.is_file():
            return path.stat().st_size
    except OSError:
        pass
    return 0


def surface_files(data):
    """Only files named by known atlas indices, including pre-1.4.5 maps.

    Never enumerate the whole data folder or remove an installation directory.
    A legacy map and an active generated snapshot may coexist on one computer.
    """
    store = data/'.landscape-local'
    if not plain(data) or not plain(store):
        raise OSError('Unexpected map directory')
    active = current(store)
    for root in (data, active):
        if not root:
            continue
        folder = root/'.landscape'
        if not (plain(root) and plain(folder) and folder.is_dir()):
            continue
        for sub in ('ground','cliffs','mainland'):
            if not plain(folder/sub):
                raise OSError('Unexpected linked map directory')
        grid, mesh = GroundTiles(root), BuildingTiles(root)
        candidates = []
        regions = [(key+'.bin', b'HYL1') for key in NAMES]
        regions.append((GROVE_CACHE, GROVE_MAGIC))
        for filename, magic in regions:
            region = folder/filename
            if not plain(region):
                raise OSError('Unexpected linked map file')
            if region.is_file():
                # Legacy map folders can contain unrelated, manually copied files.
                with region.open('rb') as stream:
                    if stream.read(4)==magic:
                        candidates.append(region)
        if grid.mouths:
            candidates.append(folder/'shafts.json')
        for sub, cells in (('ground', grid.cells), ('cliffs', grid.cliffs), ('mainland', mesh.paths)):
            if cells:
                candidates.append(folder/sub/'index.json')
                candidates.extend(folder/sub/(str(key)+'.bin') for key in cells)
        if root == active:
            candidates.extend((folder/'surface.bin',root/'grid.sha256',store/'current'))
        for path in candidates:
            if not plain(path):
                raise OSError('Unexpected linked map file')
            if path.is_file():
                yield path


def clear_surface(job):
    data, store = job.store.parent, job.store
    files = list(surface_files(data))
    if files:
        # Stage the known files first. A locked tile must not invalidate
        # the remaining map. Unknown files in the same folders stay put.
        store.mkdir(exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=store, prefix='remove-'))
        moved = []
        try:
            for path in files:
                dst = staging/str(len(moved))
                path.rename(dst)
                moved.append((path,dst))
            job.assets.set_landscape(load_snapshot(job.home, data))
        except Exception:
            for path,dst in reversed(moved):
                dst.rename(path)
            with suppress(OSError):
                staging.rmdir()
            raise
        for _,dst in moved:
            dst.unlink()
        staging.rmdir()
        for folder in sorted({p.parent for p in files}, key=lambda p:-len(p.parts)):
            if folder not in (data, store):
                with suppress(OSError):
                    folder.rmdir()
    job.issue, job.stage, job.percent = '', 'idle', 0


class ToolPackage(LandscapeJob):
    """Download/import a verified generator independently, without opening a game."""
    def __init__(self, home, data):
        super().__init__(None,home,data)
        self.path = self.store/PACKAGE
        self.checked, self.valid = None, False

    def status(self):
        with self.lock:
            size = local_size(self.path)
            try:
                stat = self.path.stat() if size == SIZE else None
                stamp = (stat.st_mtime_ns,stat.st_ctime_ns,stat.st_ino) if stat else None
                if stamp != self.checked:
                    self.valid = bool(stamp) and fingerprint(self.path)==SHA256
                    self.checked = stamp
            except OSError:
                self.checked, self.valid = None, False
            return dict(ready=self.valid, size=size, total=SIZE, busy=self.busy,
                        stage=self.stage, percent=self.percent,
                        issue=self.issue or ('integrity' if size and not self.valid else ''))

    def tick(self, stage, percent):
        super().tick(stage, min(99, max(0, (percent-1)*100//7)) if stage=='download' else percent)

    def run(self, selected, offline):
        issue = ''
        try:
            self.store.mkdir(exist_ok=True)
            if not plain(self.store) or shutil.disk_usage(self.store).free < SIZE:
                raise Problem('disk')
            with tempfile.TemporaryDirectory(dir=self.store,prefix='package-') as work:
                self.obtain(Path(work),offline,force=True)
        except Problem as exc:
            issue = str(exc)
        except OSError:
            issue = 'disk'
        except Exception:
            issue = 'invalid'
        finally:
            with self.lock:
                self.checked = None
                self.valid = False
                self.issue, self.busy = issue, False
                self.stage, self.percent = ('idle',0) if issue else ('done',100)

    def clear(self):
        if not plain(self.store) or not plain(self.path):
            raise OSError('Unexpected tool path')
        self.path.unlink(missing_ok=True)
        self.checked, self.valid = None, False
        self.issue, self.stage, self.percent = '', 'idle', 0


class ModelLibrary:
    """Coordinate jobs that share the same package and base maps."""
    actions = {
        'sky': ('start','folder','cancel','clear'),
        'ground': ('start','folder','cancel','clear'),
        'depths': ('start','folder','cancel','clear'),
        'base': ('rebuild','folder','clear'),
        'tools': ('start','offline','cancel','clear'),
    }

    def __init__(self, atlas, home, data):
        self.atlas, self.data = atlas, data
        self.tools = ToolPackage(home,data)
        self.sky = SkyJob(home,data)
        self.lock = threading.RLock()
        self.measured, self.ground_size = None, 0

    def jobs(self):
        return dict(sky=self.sky, ground=self.atlas.landscape_job, depths=self.atlas.underworld,
                    base=self.atlas.depths, tools=self.tools)

    def available(self, target):
        return not any(job.busy for key,job in self.jobs().items() if key!='base' and key!=target)

    def legacy(self, target, payload, choose):
        # The 3D renderer still requests the base grid and catalog directly.
        with self.lock:
            if not isinstance(payload,dict):
                raise ValueError()
            if payload.get('action') not in ('status','open','cancel') and not self.available(target):
                raise ValueError()
            return self.jobs()[target].command(payload, choose)

    def status(self, force=False):
        jobs = self.jobs()
        result = {k:v.command({'action':'status'},None) for k,v in jobs.items()}
        result['sky']['size'] = local_size(self.sky.path)
        result['base']['size'] = local_size(jobs['base'].file)
        result['depths']['size'] = local_size(jobs['depths'].path)
        snapshot = self.atlas.assets.landscape
        try:
            # A legacy snapshot can gain the Stonegrove cache after the
            # player first visits the area, without replacing the snapshot.
            measured = (snapshot, local_size(snapshot.ground.folder.parent/GROVE_CACHE))
            if force or self.measured != measured:
                self.ground_size = sum(p.stat().st_size for p in surface_files(self.data))
                self.measured = measured
            result['ground']['size'] = self.ground_size
        except OSError:
            result['ground'].update(size=0,issue='disk')
        return result

    def command(self, payload, choose):
        with self.lock:
            if payload=={'action':'status'}:
                return self.status()
            if payload=={'action':'index'}:
                snap = self.atlas.assets.landscape
                return [list(snap.regions),snap.buildings.cells,snap.ground.cells,snap.ground.mouths]
            if not isinstance(payload,dict) or set(payload)!={'target','action'}:
                raise ValueError()
            target, action = payload['target'], payload['action']
            if not isinstance(target,str) or action not in self.actions.get(target,()):
                raise ValueError()
            job = self.jobs()[target]
            if not self.available(target) or (getattr(job,'busy',False) and action!='cancel'):
                return self.status()
            if action=='clear' and target in ('ground','tools'):
                try:
                    with job.lock:
                        if target=='ground':
                            clear_surface(job)
                        else:
                            job.clear()
                except OSError:
                    job.issue = 'disk'
                return self.status(force=True)
            response = job.command({'action':action},choose)
            result = self.status()
            # Base survey errors are transient and must survive the status read.
            if target=='base':
                result[target].update(response)
            return result
