import unittest
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[2] / 'subsystems/environment/environment_routes.py').read_text()


class DebugMatterStateTests(unittest.TestCase):
    def test_debug_block_does_not_report_the_unsaved_last_command(self):
        # last_command is held in memory only (matter_runtime.write_state drops it), so the file never has it.
        self.assertNotIn('last_command', SOURCE)


if __name__ == '__main__':
    unittest.main()
