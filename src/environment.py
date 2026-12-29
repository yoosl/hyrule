"""Read-only clock and local weather for a verified TotK Recomp player."""
import json
import math
import struct
import time

from realtime import Unavailable

# Only used after the existing Recomp 0.5.4 / TotK 1.4.3 build and player
# checks. A different layout must leave positioning and the rest of the UI usable.
WORLD_SLOT = 0x3A83968
WORLD_TABLE = 0x37395D8
ENV_TABLE = 0x3737B08
CLOCK_TABLE = 0x3738DD8
WEATHER_TABLE = 0x3737608
WEATHER = ('clear', 'cloudy', 'rain', 'heavyRain', 'snow', 'heavySnow',
           'thunder', 'thunderRain', 'sunShower', 'caveRain', 'blizzard')
LIGHT_DEFAULTS = dict(lighting=True, strength=100)
DEFAULTS = dict(visible=True, clock=True, weather=True, share=True, minute=720, kind='clear', **LIGHT_DEFAULTS)
POLL = .5


def read_clock(game, env):
    clock = game.ptr(env + 16)
    if not clock:
        raise Unavailable('loading')
    if game.ptr(clock) != game.base + CLOCK_TABLE:
        raise Unavailable('version')
    # Respect the game's clock override and the five-minute HUD intervals.
    raw = game.read(clock + 8, 84)
    offset = 80 if raw[2] & 2 else 32
    seconds, = struct.unpack_from('<f', raw, offset)
    if not math.isfinite(seconds) or not 0 <= seconds < 86400 or game.ptr(env + 16) != clock:
        raise Unavailable('loading')
    return int(seconds // 300) * 5


def read_weather(game, env):
    # Follow the active source selected by the game's two blend weights.
    first, last = struct.unpack('<ff', game.read(env + 244, 8))
    if not (0 <= first <= 1 and 0 <= last <= 1):
        raise Unavailable('loading')
    slot = 592 if last > .5 else 576 if first > .5 else 584
    source = game.ptr(env + slot)
    if not source:
        raise Unavailable('loading')
    if game.ptr(source) != game.base + WEATHER_TABLE:
        raise Unavailable('version')
    code, = struct.unpack('<i', game.read(source + 68, 4))
    if not 0 <= code < len(WEATHER) or game.ptr(env + slot) != source:
        raise Unavailable('loading')
    return WEATHER[code]


def read_environment(game, clock=True, weather=True):
    """Read one coherent frame. Never infer game time from the PC clock."""
    base = game.base
    scene = game.scene()
    world = game.ptr(base + WORLD_SLOT)
    if not scene or not world:
        raise Unavailable('loading')
    if game.ptr(world) != base + WORLD_TABLE:
        raise Unavailable('version')
    env = game.ptr(world + 184)
    if not env:
        raise Unavailable('loading')
    if game.ptr(env) != base + ENV_TABLE:
        raise Unavailable('version')
    minute = read_clock(game, env) if clock else None
    kind = read_weather(game, env) if weather else None
    if (game.scene() != scene or game.ptr(base + WORLD_SLOT) != world or
            game.ptr(world + 184) != env):
        raise Unavailable('loading')
    return minute, kind


def checked(options):
    if (type(options) is not dict or options.keys() != DEFAULTS.keys() or
            any(type(options[k]) is not bool for k in ('visible','clock','weather','share','lighting')) or
            type(options['strength']) is not int or not 10 <= options['strength'] <= 100 or
            type(options['minute']) is not int or not 0 <= options['minute'] < 1440 or
            options['kind'] not in WEATHER):
        raise ValueError('Invalid environment settings')
    return options


class Environment:
    """Called under Atlas.lock. Phone clients can only see the last sanitized reading."""
    def __init__(self, home):
        self.path = home/'environment.json'
        self.options = DEFAULTS.copy()
        try:
            if self.path.stat().st_size <= 2048:
                saved = json.loads(self.path.read_bytes())
                # Preserve the user's clock, sharing and preview preferences from v1.5.0.
                if type(saved) is dict and saved.keys() == DEFAULTS.keys() - LIGHT_DEFAULTS.keys():
                    saved.update(LIGHT_DEFAULTS)
                self.options = checked(saved)
        except (ValueError, OSError, RecursionError):
            pass
        # Preview is session-only. A new launch always tries live telemetry.
        self.preview = False
        self.reset()

    def reset(self, status='waiting', scope=None):
        self.scope = scope
        self.status = status
        self.last = None
        self.updated = self.next = 0

    def configure(self, payload, save):
        if type(payload) is not dict or set(payload) != {'options','preview'} or type(payload['preview']) is not bool:
            raise ValueError('Invalid environment settings')
        options = checked(payload['options'])
        if options != self.options:
            save(self.path, options)
            if any(options[k] != self.options[k] for k in ('clock', 'weather')):
                self.next = 0
                if not (options['clock'] or options['weather']):
                    self.reset('off', self.scope)
                elif self.status == 'off':
                    self.reset(scope=self.scope)
            self.options = options.copy()
        if self.preview != payload['preview']:
            self.next = 0
        self.preview = payload['preview']

    def observe(self, tracker, scope, status, now):
        if self.scope != scope:
            self.reset(scope=scope)
        if not (self.options['weather'] or self.options['clock']):
            self.reset('off', scope)
            return
        if status in ('waiting','pinned','profile','denied','version','off'):
            self.reset(status, scope)
            return
        if status != 'live':
            self.next = 0
            self.status = status
            return
        if now < self.next:
            return
        self.next = now + POLL
        try:
            with tracker.lock:
                game = tracker.game
                if not game:
                    raise Unavailable('loading')
                clock, weather = self.options['clock'], self.options['weather']
                try:
                    game.require_gameplay()
                except Unavailable as exc:
                    if str(exc) != 'interface':
                        raise
                    # Do not substitute transient values from loading screens.
                    held = self.last
                    if (self.status == 'paused' and held and
                            (not clock or held[0] is not None) and (not weather or held[1] is not None)):
                        return
                    self.status = 'paused'
                else:
                    self.status = 'live'
                reading = read_environment(game, clock, weather)
                game.field()
                self.last = reading
                self.updated = now
        except Unavailable as exc:
            self.status = str(exc)
            if self.status == 'version':
                self.last = None
        except (OSError, ValueError, OverflowError, struct.error):
            self.status = 'loading'

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        opts = self.options
        status = self.status
        if self.preview:
            return dict(source='preview',status='preview',minute=opts['minute'],weather=opts['kind'])
        if status == 'live' and now-self.updated > 3:
            status = 'disconnected'
        if self.last:
            minute, weather = self.last
            source = 'live' if status == 'live' else 'held'
        else:
            minute, weather, source = 720, 'clear', 'example'
        return dict(source=source, status=status, minute=minute if opts['clock'] else None,
                    weather=weather if opts['weather'] else None)

    def public(self, scope):
        if not self.options['share'] or (not self.preview and (not self.last or not scope or scope != self.scope)):
            return {}
        reading = self.snapshot()
        if reading['minute'] is None and reading['weather'] is None:
            return {}
        return {'environment': reading}

    def report(self):
        return dict(options=self.options.copy(),preview=self.preview,reading=self.snapshot())
