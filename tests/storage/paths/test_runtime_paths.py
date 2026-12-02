import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server_core.paths import (
    build_runtime_paths,
    prepare_runtime_directories,
)


class RuntimePathTests(unittest.TestCase):
    def test_activity_history_is_outside_source_tree(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_root = root / "source"
            data_root = root / "app-data"
            source_root.mkdir()

            with patch.dict(
                os.environ,
                {"KOTIBOT_DATA_DIR": str(data_root)},
                clear=True,
            ):
                paths = build_runtime_paths(source_root)

            self.assertEqual(
                paths.activity_state_file,
                data_root / "logs" / "activity" / "activity_state.json",
            )
            self.assertNotIn(
                source_root.resolve(),
                paths.activity_state_file.resolve().parents,
            )

    def test_security_audit_is_outside_source_tree(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_root = root / "source"
            data_root = root / "app-data"
            source_root.mkdir()

            with patch.dict(
                os.environ,
                {"KOTIBOT_DATA_DIR": str(data_root)},
                clear=True,
            ):
                paths = build_runtime_paths(source_root)

            self.assertEqual(
                paths.security_audit_file,
                data_root / "logs" / "security" / "security_audit.jsonl",
            )
            self.assertNotIn(
                source_root.resolve(),
                paths.security_audit_file.resolve().parents,
            )

    def test_log_dir_moves_every_log_destination_off_the_data_root(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_root = root / "source"
            source_root.mkdir()

            with patch.dict(
                os.environ,
                {
                    "KOTIBOT_DATA_DIR": str(root / "app-data"),
                    "KOTIBOT_LOG_DIR": str(root / "ssd-logs"),
                },
                clear=True,
            ):
                paths = build_runtime_paths(source_root)

            logs = (root / "ssd-logs").resolve()
            self.assertEqual(paths.log_root, logs)
            self.assertEqual(paths.security_audit_file, logs / "security" / "security_audit.jsonl")
            self.assertEqual(paths.activity_state_file, logs / "activity" / "activity_state.json")
            self.assertEqual(paths.notification_queue_file, logs / "notifications" / "notification_queue.jsonl")

    def test_relative_log_dir_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "source").mkdir()

            with patch.dict(
                os.environ,
                {"KOTIBOT_DATA_DIR": str(root / "d"), "KOTIBOT_LOG_DIR": "logs"},
                clear=True,
            ):
                with self.assertRaises(RuntimeError):
                    build_runtime_paths(root / "source")

    def test_prepare_creates_private_log_directories(self):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source_root = root / "source"
            data_root = root / "app-data"
            source_root.mkdir()

            with patch.dict(
                os.environ,
                {"KOTIBOT_DATA_DIR": str(data_root)},
                clear=True,
            ):
                paths = build_runtime_paths(source_root)
                prepare_runtime_directories(paths)

            for directory in (
                paths.activity_log_dir,
                paths.security_log_dir,
            ):
                self.assertTrue(directory.is_dir())

                if os.name != "nt":
                    mode = stat.S_IMODE(
                        directory.stat().st_mode
                    )
                    self.assertEqual(mode, 0o700)

    def test_data_root_inside_source_tree_is_rejected(self):
        with TemporaryDirectory() as temp_dir:
            source_root = Path(temp_dir) / "source"
            source_root.mkdir()

            with patch.dict(
                os.environ,
                {
                    "KOTIBOT_DATA_DIR": str(
                        source_root / "runtime"
                    )
                },
                clear=True,
            ):
                with self.assertRaisesRegex(
                    RuntimeError,
                    "outside the source tree",
                ):
                    build_runtime_paths(source_root)


if __name__ == "__main__":
    unittest.main()
