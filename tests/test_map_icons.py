"""No game assets, user profile, launcher database or native codecs needed."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import map_icons
import saves


class LocalSymbols(unittest.TestCase):
    def test_missing_installation(self):
        with tempfile.TemporaryDirectory() as d, patch('pathlib.Path.home', return_value=Path(d)):
            home = Path(d)
            with patch.dict('os.environ', {'TOTK_GAME':'', 'APPDATA':d}):
                self.assertEqual(map_icons.local_icons(home), {})
                self.assertEqual(saves.automatic(home)[0], saves.default_game()/'profile')

    def test_unknown_archive(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            folder = home/'romfs'
            folder.mkdir()
            (folder/'romfs.bin').write_bytes(b'incompatible')
            (folder/'index.json').write_bytes(b'{}')
            with patch('saves.game_roots',return_value=[(home,'test')]), patch.dict('os.environ',{'TOTK_GAME':''}):
                self.assertEqual(map_icons.local_icons(home), {})

    def test_relocated_member_requires_exact_content(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'index.json').write_bytes(b'{"files":[{"path":"UI/item","offset":3}]}')
            spec = ('UI/item', 1, 4, hashlib.sha256(b'test').hexdigest())
            self.assertEqual(map_icons._member(io.BytesIO(b'xxxtexttest'), folder, ('UI/item',7,*spec[2:])), b'test')
            self.assertEqual(map_icons._member(io.BytesIO(b'xxxtest'), folder, spec), b'test')
            with self.assertRaises(ValueError):
                map_icons._member(io.BytesIO(b'xxxtext'), folder, spec)

    def test_decode_failure_preserves_offline_map(self):
        with patch('map_icons._read', side_effect=RuntimeError('codec')), patch.dict('os.environ',{'TOTK_GAME':str(Path.cwd())}):
            self.assertEqual(map_icons.local_icons(Path.cwd()), {})


if __name__ == '__main__':
    unittest.main()
