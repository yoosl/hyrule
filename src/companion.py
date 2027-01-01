"""Optional TotK Recomp 0.6.0 loopback feed. Only used for a verified player."""
import ctypes
import json
import math
import os
import re
import socket
import struct
import threading
import time

DEFAULTS = {'mode': 'auto', 'port': 7777}
# The log reflects F1 changes and TOTK_CONTROL overrides, including custom ports.
LISTENER = re.compile(rb'control: (?:listening on 127\.0\.0\.1:(\d{1,5})\b|stopped listening|cannot listen)')


def valid_options(value):
    return (type(value) is dict and value.keys() == DEFAULTS.keys()
            and value['mode'] in ('auto', 'prefer', 'memory')
            and type(value['port']) is int and 1 <= value['port'] <= 65535)


def discover(folder):
    try:
        with (folder/'logs/totk.log').open('rb') as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - 128*1024))
            events = LISTENER.findall(stream.read(128*1024))
            if not events and size > 128*1024:
                stream.seek(0)
                events = LISTENER.findall(stream.read(512*1024))
            if events:
                return int(events[-1] or 0)
    except OSError:
        pass
    try:
        with (folder/'totk.ini').open('rb') as stream:
            ports = re.findall(rb'(?im)^[ \t]*control[ \t]*=[ \t]*(\d{1,5})\b', stream.read(256*1024))
            if ports:
                return int(ports[-1])
    except OSError:
        pass
    return 0


def owns_socket(pid, port, peer=0):
    """Do not send commands to another local application or another game instance."""
    if os.name != 'nt':
        return False
    table = ctypes.windll.iphlpapi.GetExtendedTcpTable
    size = ctypes.c_ulong()
    # MIB_TCPTABLE_OWNER_PID, IPv4 listeners (3) or connections (4).
    kind = 4 if peer else 3
    if table(None, ctypes.byref(size), False, socket.AF_INET, kind, 0) != 122:
        return False
    if not 4 <= size.value <= 8*1024*1024:
        return False
    buf = ctypes.create_string_buffer(size.value)
    if table(buf, ctypes.byref(size), False, socket.AF_INET, kind, 0):
        return False
    count, = struct.unpack_from('<I', buf)
    if 4 + 24*count > size.value:
        return False
    for i in range(count):
        state, addr, local, remote, other, owner = struct.unpack_from('<6I', buf, 4 + i*24)
        if owner == pid and addr == 0x0100007f and local == socket.htons(port):
            if not peer and state == 2:
                return True
            if peer and state == 5 and remote == addr and other == socket.htons(peer):
                return True
    return False


def request(stream, command):
    stream.write(command + b'\n')
    stream.flush()
    line = stream.readline(2048)
    if not line.endswith(b'\n'):
        raise ValueError('truncated reply')
    reply = json.loads(line)
    if type(reply) is not dict or reply.get('ok') is not True or type(reply.get('data')) is not dict:
        raise ValueError('no game data')
    return reply['data']


def location(data):
    x, y, z, heading = (data.get(key) for key in ('x', 'y', 'z', 'heading'))
    if not all(type(n) in (int, float) and math.isfinite(n) for n in (x, y, z, heading)):
        raise ValueError('invalid position')
    if (abs(x) > 6000 or abs(z) > 5000 or not -4000 < y < 8000 or
            (x == y == z == 0) or not 0 <= heading <= 360):
        raise ValueError('out of range')
    # Recomp already supplies north-clockwise heading. Its raw yaw uses +Z.
    return x, y, z, heading % 360


class Companion:
    """One short-lived worker per verified process. The UI/overlay never waits on TCP."""
    def __init__(self, game, options):
        self.pid, self.folder = game.pid, game.folder
        self.build, self.version = game.build, game.version
        self.manual = options['port'] if options['mode'] == 'prefer' else 0
        self.stop = threading.Event()
        self.latest = None
        self.barrier = self.active = time.monotonic()
        self.status, self.port = 'connecting', 0
        self.worker = threading.Thread(target=self.run, name='Recomp position', daemon=True)
        self.worker.start()

    def close(self):
        self.stop.set()
        self.invalidate()

    def invalidate(self):
        # Also invalidate an outstanding request from before a scene change.
        self.barrier = time.monotonic()
        self.latest = None

    def read(self, now):
        self.active = now
        sample = self.latest
        if sample and self.barrier < sample[0] and now - sample[0] < (.12 if self.manual else .08):
            return sample[1]
        return None

    def run(self):
        while not self.stop.is_set():
            if time.monotonic() - self.active > 1.2:
                self.status = 'idle'
                self.stop.wait(.2)
                continue
            try:
                self.port = self.manual or discover(self.folder)
                if not 1 <= self.port <= 65535:
                    self.status = 'off'
                elif not owns_socket(self.pid, self.port):
                    self.status = 'unavailable'
                else:
                    self.status = 'connecting'
                    self.poll()
            except (OSError, ValueError, OverflowError, RecursionError):
                self.status = 'unavailable'
            finally:
                self.latest = None
            self.stop.wait(.8 if self.manual else 1.5)

    def poll(self):
        with socket.create_connection(('127.0.0.1', self.port), .25) as sock:
            if not owns_socket(self.pid, self.port, sock.getsockname()[1]):
                self.status = 'unavailable'
                return
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with sock.makefile('rwb') as stream:
                info = request(stream, b'state')
                if info.get('game') != self.version or info.get('recomp') != self.build:
                    self.status = 'mismatch'
                    return
                if info.get('in_world') is not True:
                    self.status = 'idle'
                    return
                while not self.stop.is_set():
                    tick = time.perf_counter()
                    start = time.monotonic()
                    if start - self.active > 1.2:
                        self.status = 'idle'
                        return
                    point = location(request(stream, b'pos'))
                    self.latest = start, point
                    self.status = 'connected'
                    # Bound the request rate even when the game has uncapped FPS.
                    period = .15 if start - self.active > .16 else 1/30
                    self.stop.wait(max(0, tick + period - time.perf_counter()))
