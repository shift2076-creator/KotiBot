import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from subsystems.notifications.kotibot_push import KotiBotPushQueue


class _Response:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b"{}"


class _Credentials:
    token = "test-access-token"


class PushTargetTests(unittest.TestCase):
    def _sent(self, method, value, *args):
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            queue = KotiBotPushQueue(root / "queue.jsonl", service_account_file=root / "account.json")
            queue._project_id = "test-project"
            with patch.object(queue, "_fcm_credentials", return_value=_Credentials()), patch(
                "subsystems.notifications.kotibot_push.urlrequest.urlopen",
                return_value=_Response(),
            ) as urlopen:
                self.assertTrue(getattr(queue, method)(value, *args)["ok"])
            return json.loads(urlopen.call_args.args[0].data)["message"]

    def test_installation_id_is_sent_as_fid(self):
        for method, args in (("send_fcm", ("t", "b")), ("send_fcm_data", ())):
            message = self._sent(method, "cAbC123-_xyzDEF456ghiJ", *args)
            self.assertEqual(message["fid"], "cAbC123-_xyzDEF456ghiJ")
            self.assertNotIn("token", message)

    def test_registration_token_is_still_sent_as_token(self):
        for method, args in (("send_fcm", ("t", "b")), ("send_fcm_data", ())):
            message = self._sent(method, "abc123:APA91bExample", *args)
            self.assertEqual(message["token"], "abc123:APA91bExample")
            self.assertNotIn("fid", message)


if __name__ == "__main__":
    unittest.main()
