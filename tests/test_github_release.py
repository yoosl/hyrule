"""Exercise the real Release assets with a loopback GitHub endpoint and a disposable client."""
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/d) for d in ('tests', 'tools', 'src', '.build/deps')]
from test_updates import await_phase, invoke
from github_release import VERSION, prepare, verify_folder
import release
import update_sources as feeds
from updates import Updates, verify
from atlas_data import FILES, inventory

SOURCE = 'github:yoosl/hyrule'
PREFIX = '/yoosl/hyrule/releases/latest/download/'


@contextlib.contextmanager
def github(assets):
    calls = []

    class Server(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            name = self.path.removeprefix(PREFIX)
            if (not self.path.startswith(PREFIX) or '/' in name or '\\' in name
                    or not (assets/name).is_file()):
                self.send_error(404)
                return
            path = assets/name
            self.send_response(200)
            self.send_header('Content-Length', str(path.stat().st_size))
            self.end_headers()
            with path.open('rb') as f:
                shutil.copyfileobj(f, self.wfile)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Server) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), feeds.Direct(False))

        class Loopback:
            @staticmethod
            def open(request, timeout):
                # Only the final HTTP transport is replaced. Test production URL construction.
                url = request.full_url
                assert url.startswith('https://github.com'+PREFIX), url
                target = 'http://127.0.0.1:'+str(server.server_port)+url.removeprefix('https://github.com')
                return opener.open(urllib.request.Request(target, headers=request.headers), timeout=timeout)
        try:
            with patch.object(feeds, 'build_opener', return_value=Loopback):
                yield calls
        finally:
            server.shutdown()
            thread.join()


def preferences(tmp):
    args = (tmp/'app', tmp/'prefs', release.OUT, VERSION)
    def client():
        return Updates(*args, default_source=feeds.OFFICIAL_FEED)
    assert client().view['source'] == SOURCE and client().view['automatic']
    custom = 'github:example/maps'
    client().command(dict(action='configure', source=custom, automatic=False))
    assert client().view['source'] == custom and not client().view['automatic']
    client().command(dict(action='configure', source='', automatic=False))
    assert not client().view['source'] and not client().view['automatic']
    local = tmp/'app/UpdateFeed'
    local.mkdir(parents=True)
    (local/'latest.json').write_bytes(b'{}')
    assert not Updates(tmp/'app', tmp/'clean', release.OUT, VERSION,
                       default_source=feeds.OFFICIAL_FEED).view['source']
    print('PASS GitHub default, opt-out, custom source and local UpdateFeed')


def upgrade(tmp):
    current = prepare(VERSION)
    assets = current/'assets'
    raw = (assets/'latest.json').read_bytes()
    files = verify(raw, True)['files']
    assert {p.name for p in assets.glob('*.bin')} == {f['sha256']+'.bin' for f in files.values()}
    historical = prepare('v1.2')
    with zipfile.ZipFile(historical/'assets/hyrule-v1.2.zip') as z:
        z.extractall(tmp)
    root = tmp/'hyrule-v1.2'
    old = (root/feeds.ACTIVE).read_bytes()
    original = inventory(root/'data')
    s = Updates(root, tmp/'old-settings', release.OUT, 'v1.2')
    s.command(dict(action='configure', source=SOURCE, automatic=True))
    with github(tmp/'empty') as calls:
        s.command(dict(action='startup'))
        assert '暂未找到 GitHub' in await_phase(s, 'error')['message']
        assert calls == [PREFIX+'latest.json'] and (root/feeds.ACTIVE).read_bytes() == old
    with github(assets) as calls:
        s.command(dict(action='check'))
        state = await_phase(s, 'available')
        assert calls == [PREFIX+'latest.json']
        missing = [f for key, f in files.items() if key == 'program' or original[key] != f['sha256']]
        assert state['count'] == len(missing) and state['reuse'] == len(FILES)+1-len(missing)
        assert state['total'] == sum(f['size'] for f in missing)
        s.command(dict(action='download'))
        assert await_phase(s, 'ready')['done'] == state['total']
        assert sorted(calls[1:]) == sorted(PREFIX+f['sha256']+'.bin' for f in missing)
        print('PASS requests', calls, 'downloaded', state['total'], 'bytes, reused', state['reuse'])
        # PROBE runs the normal installation with the new UI in diagnostic mode.
        release.csc(root/'Update/Updater.exe', [ROOT/'src/ReleaseTrust.cs', ROOT/'src/UpdateHost.cs'],
                    public=release.PUBLIC, define='PROBE')
        code, result = invoke(root, s.stage(raw).name)
        assert code == 0 and (root/feeds.ACTIVE).read_bytes() == raw, result
        assert (root/'Backup/previous.json').read_bytes() == old and inventory(root/'data') == original
        subprocess.run([root/release.ENTRY, '--verify'], cwd=root, check=True,
                       timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        after = Updates(root, tmp/'fresh', release.OUT, VERSION, default_source=feeds.OFFICIAL_FEED)
        after.command(dict(action='startup'))
        assert await_phase(after, 'latest')['latest'] == VERSION
        assert calls[-1] == PREFIX+'latest.json' and len(calls) == len(missing)+2
        print('PASS', result, 'old launcher, rollback backup, subsequent manifest-only check')
        # Do not advance a different program when the version number has not changed.
        archive = ROOT/'发行包'/(VERSION+'-GitHub接入前')/feeds.ACTIVE
        if archive.is_file():
            (root/feeds.ACTIVE).write_bytes(archive.read_bytes())
            after.command(dict(action='check'))
            assert '同版本' in await_phase(after, 'error')['message']
            assert (root/feeds.ACTIVE).read_bytes() == archive.read_bytes()
            print('PASS same-version conflict refused')
        assert not (root/'data/updates').exists() or len(missing) > 1


def refuse_unlisted(tmp):
    folder = tmp/'extra'
    (folder/'assets').mkdir(parents=True)
    (folder/'Release.md').write_text('test', encoding='utf8')
    (folder/'assets/do-not-ship.txt').write_bytes(b'unlisted')
    try:
        verify_folder(folder, {}, 'test')
    except ValueError:
        return
    raise AssertionError('extra file accepted')


if __name__ == '__main__':
    import clr
    clr.AddReference(str(ROOT/'.build/AtlasWindow.dll'))
    with tempfile.TemporaryDirectory(dir=ROOT/'.build', prefix='github-test-') as temp:
        tmp = Path(temp)
        preferences(tmp)
        refuse_unlisted(tmp)
        upgrade(tmp)
