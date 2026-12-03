import os
import tempfile
import unittest
from pathlib import Path
from threading import Lock
from unittest import mock

from flask import Flask

from subsystems.soundboard import soundboard_routes


class InlineThread:
    def __init__(self, target, daemon=None):
        self.start = target


class PlaybackDeviceTests(unittest.TestCase):
    def commands(self, environment, volume=None):
        with tempfile.TemporaryDirectory() as folder:
            wav = Path(folder) / 'Bells' / 'bell.wav'
            wav.parent.mkdir()
            wav.write_bytes(b'RIFF')
            routes = soundboard_routes.register_soundboard_routes(
                Flask(__name__), {'base_dir': folder, 'wav_dir': folder, 'state_lock': Lock(), 'clients': {}})
            with mock.patch.dict(os.environ, environment), \
                    mock.patch.object(soundboard_routes, 'Thread', InlineThread), \
                    mock.patch.object(soundboard_routes, 'which', lambda name: name), \
                    mock.patch.object(soundboard_routes.subprocess, 'run') as run:
                run.return_value.returncode = 0
                routes['play_wav_file']('Bells/bell.wav', volume=volume)
            return [call.args[0] for call in run.call_args_list]

    def test_a_named_device_plays_through_ffmpeg_at_the_category_volume(self):
        (command,) = self.commands({'KOTIBOT_SOUND_DEVICE': 'bluealsa'})
        self.assertEqual(command[0], 'ffmpeg')
        self.assertIn('volume=0.25', command)
        self.assertEqual(command[-3:], ['-f', 'alsa', 'bluealsa'])

    def test_a_requested_volume_is_applied(self):
        (command,) = self.commands({'KOTIBOT_SOUND_DEVICE': 'bluealsa'}, volume=60)
        self.assertIn('volume=0.60', command)

    def test_without_a_device_the_desktop_players_are_unchanged(self):
        (command,) = self.commands({'KOTIBOT_SOUND_DEVICE': ''})
        self.assertEqual(command[0], 'ffplay')


if __name__ == '__main__':
    unittest.main()
