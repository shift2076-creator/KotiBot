import logging
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import unittest

from server_core import app_logging


class AppLoggingTests(unittest.TestCase):
    def setUp(self):
        self.root = logging.getLogger()
        self.saved_handlers = list(self.root.handlers)
        self.saved_level = self.root.level

        def restore():
            for handler in list(self.root.handlers):
                if handler not in self.saved_handlers:
                    self.root.removeHandler(handler)
                    handler.close()
            for handler in self.saved_handlers:
                if handler not in self.root.handlers:
                    self.root.addHandler(handler)
            self.root.setLevel(self.saved_level)

        self.addCleanup(restore)

    def test_unset_or_relative_directory_changes_nothing(self):
        before = list(self.root.handlers)
        self.assertIsNone(app_logging.configure_app_logging({}))
        self.assertIsNone(app_logging.configure_app_logging({"KOTIBOT_LOG_DIR": "relative"}))
        self.assertEqual(self.root.handlers, before)

    def test_records_go_to_a_private_file_and_not_to_stderr(self):
        self.root.addHandler(logging.StreamHandler(sys.stderr))

        with TemporaryDirectory() as directory:
            path = app_logging.configure_app_logging({"KOTIBOT_LOG_DIR": directory})
            self.assertEqual(path, (Path(directory) / "app" / "kotibot.log"))
            self.assertFalse([
                h for h in self.root.handlers
                if type(h) is logging.StreamHandler
            ])

            logging.getLogger("kotibot.test").info("quiet")
            logging.getLogger("kotibot.test").warning("worth keeping")
            for handler in self.root.handlers:
                handler.flush()

            text = path.read_text()
            self.assertIn("worth keeping", text)
            self.assertNotIn("quiet", text)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_configuring_twice_adds_one_handler(self):
        with TemporaryDirectory() as directory:
            environment = {"KOTIBOT_LOG_DIR": directory}
            first = app_logging.configure_app_logging(environment)
            second = app_logging.configure_app_logging(environment)
            self.assertEqual(first, second)
            self.assertEqual(
                len([h for h in self.root.handlers if getattr(h, "_kotibot_file_handler", False)]),
                1,
            )

    def test_log_size_is_capped_by_rotation(self):
        with TemporaryDirectory() as directory:
            path = app_logging.configure_app_logging({"KOTIBOT_LOG_DIR": directory})
            for _ in range(40):
                logging.getLogger("kotibot.test").warning("x" * 20000)
            for handler in self.root.handlers:
                handler.flush()

            sizes = [p.stat().st_size for p in path.parent.iterdir()]
            self.assertLessEqual(len(sizes), 2)
            self.assertLessEqual(max(sizes), app_logging.MAX_LOG_BYTES + 25000)

    def test_unusable_directory_falls_back_without_raising(self):
        with TemporaryDirectory() as directory:
            blocker = Path(directory) / "file"
            blocker.write_text("not a directory")
            before = list(self.root.handlers)
            self.assertIsNone(
                app_logging.configure_app_logging({"KOTIBOT_LOG_DIR": str(blocker / "logs")})
            )
            self.assertEqual(self.root.handlers, before)


if __name__ == "__main__":
    unittest.main()
