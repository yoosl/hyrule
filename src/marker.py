"""Project just the active navigation leg. The WebView never sees a PID or a camera."""
import math
import threading
import time

from realtime import Unavailable, player_scope, project


def validate_goal(goal):
    if goal is None:
        return
    def coordinate(value, limit):
        return type(value) in (int, float) and -limit <= value <= limit
    if not (type(goal) is dict and set(goal) == {'x', 'y', 'h', 'name', 'group'} and
            coordinate(goal['x'], 6000) and coordinate(goal['y'], 5000) and
            (goal['h'] is None or coordinate(goal['h'], 8000)) and
            all(type(s) is str and 0 < len(s) <= 96 and
                all(ord(c) >= 32 and not 0xd800 <= ord(c) <= 0xdfff for c in s)
                for s in (goal['name'], goal['group']))):
        raise ValueError('无效导航目标')


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def dot(a, b):
    return sum(i*j for i, j in zip(a, b))


def unit(a):
    length = math.hypot(*a)
    if not 1e-5 < length < 1e6:
        raise Unavailable('camera')
    return tuple(i/length for i in a)


def screen_point(camera, player, goal):
    """Return normalized coordinates (right/down), angle clockwise from up, mode and distance."""
    eye, look, up, fov, aspect = camera
    forward = unit(tuple(t-e for t, e in zip(look, eye)))
    right = unit(cross(forward, up))
    vertical = cross(right, forward)
    scale = math.tan(fov / 2)
    dx, dy = goal['x'] - player['x'], goal['y'] - player['y']
    distance = round(math.hypot(dx, dy))
    if goal['h'] is None:
        # A pin without altitude has only a bearing. Put it on a compass rail.
        direction = unit((right[0], 0, right[2]))
        side = dx*direction[0] - dy*direction[2]
        ahead = dx*direction[2] + dy*direction[0]
        x = side / (max(.01, ahead)*scale*aspect)
        return max(-1., min(1., x)), -1., math.degrees(math.atan2(side, ahead)), 'bearing', distance
    # World +Y is vertical. Map north is -Z and map altitude is measured from 106 m.
    delta = goal['x']-eye[0], goal['h']+106-eye[1], -goal['y']-eye[2]
    depth = dot(delta, forward)
    side, down = dot(delta, right), -dot(delta, vertical)
    if depth > .01:
        x, y = side/(depth*scale*aspect), down/(depth*scale)
        if abs(x) <= 1 and abs(y) <= 1:
            return x, y, 0., 'pin', distance
    else:
        # Perspective division would invert a target behind the camera. Use a
        # rear hemisphere bearing, including a stable down cue directly astern.
        down = max(down, -depth, .01)
    k = max(abs(side)/aspect, abs(down), .0001)
    return side/(aspect*k), down/k, math.degrees(math.atan2(side, -down)), 'edge', distance


class MarkerFeed:
    """A short, renewable lease prevents orphan overlays after a page reload."""
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.changed = threading.Event()
        self.goal = self.worker = None
        self.closed = False
        self.until = 0
        self.status = 'waiting'
        self.last_frame = None

    def has_live_frame(self):
        # A delayed marker heartbeat cannot tell us if the game is in a menu
        # right now. Use the camera worker's last successful frame instead.
        with self.lock:
            return (not self.closed and self.goal is not None and self.last_frame is not None
                    and time.monotonic() - self.last_frame < .25)

    def set_goal(self, goal):
        validate_goal(goal)
        with self.lock:
            desktop = self.app.desktop
            if self.closed or desktop is None or not desktop.MarkerEnabled:
                goal = None
            if self.goal != goal:
                self.goal = goal
                self.last_frame = None
                self.status = 'waiting'
                if desktop is not None:
                    desktop.ClearMarker()
                self.changed.set()
            if goal:
                self.until = time.monotonic() + 5
                if self.worker is None or not self.worker.is_alive():
                    self.status = 'waiting'
                    self.worker = threading.Thread(target=self.run, name='Navigation marker', daemon=True)
                    self.worker.start()
            return {'status': self.status}

    def close(self):
        with self.lock:
            self.closed = True
            self.goal = None
            self.changed.set()
        if self.worker:
            self.worker.join(1)

    def frame(self, goal):
        app = self.app
        with app.lock:
            current = app.current
            if not current or not app.tracking.options['realtime'] or current[0][2]['group'] != goal['group']:
                raise Unavailable('waiting')
        last, origin, saved = current
        live = app.live
        with live.lock:
            live.connect(player_scope(last, origin), time.monotonic())
            game = live.game
            if not app.desktop.MarkerForeground(game.pid):
                raise Unavailable('background')
            game.field()
            game.require_gameplay()
            transform, camera = game.view()
            player = project(transform, saved)
        x, y, angle, mode, distance = screen_point(camera, player, goal)
        return game.pid, x, y, angle, mode, distance, camera[4], goal['name']

    def run(self):
        while True:
            with self.lock:
                self.changed.clear()
                if self.closed:
                    return
                if time.monotonic() >= self.until and self.goal:
                    self.goal = self.last_frame = None
                    self.status = 'waiting'
                    self.app.desktop.ClearMarker()
                goal = self.goal
                if not goal:
                    self.worker = None
                    return
            start = time.perf_counter()
            try:
                frame = self.frame(goal)
                status = 'live'
            except Unavailable as exc:
                frame, status = None, str(exc)
            except (OSError, ArithmeticError, ValueError):
                frame, status = None, 'camera'
            with self.lock:
                if goal is not self.goal or self.closed or time.monotonic() >= self.until:
                    continue
                self.status = status
                if frame:
                    self.app.desktop.SetMarker(*frame)
                    self.last_frame = time.monotonic()
                else:
                    self.last_frame = None
                    self.app.desktop.ClearMarker()
            if frame:
                # Python 3.12 sleep uses a high-resolution timer on Windows.
                # The UI receives only the newest frame, without a second polling cycle.
                time.sleep(max(.001, 1/120 - (time.perf_counter() - start)))
            else:
                interval = .025 if status == 'interface' else .05 if status in (
                    'camera', 'background', 'loading') else .45
                self.changed.wait(interval)
