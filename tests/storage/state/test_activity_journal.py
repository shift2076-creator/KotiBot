import tempfile
import unittest
from pathlib import Path

from server_core.io import flush_json_writes
from subsystems.activities.activity_log import KotiBotActivityLog


def record(log, state, device='d1'):
    return log.record_state_change(deviceID=device, name='Plug', kind='tapo_power', state=state,
                                   status=state, icon='power', accent='purple', record_initial=True)


class ActivityJournalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(flush_json_writes)
        self.path = Path(folder.name) / 'activity' / 'activity_state.json'

    def states(self, log):
        return [item['state'] for item in log.recent(limit=50)]

    def test_a_new_entry_is_appended_without_rewriting_the_history(self):
        log = KotiBotActivityLog(self.path)
        flush_json_writes()
        before = self.path.read_bytes()
        record(log, 'on')
        log.record_event(deviceID='d2', name='Route', kind='automation_route', state='Ran', status='', icon='', accent='')
        flush_json_writes()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(log.journal_file.read_text().splitlines()), 2)
        self.assertEqual(log.journal_file.stat().st_mode & 0o777, 0o600)

    def test_a_restart_keeps_entries_and_signatures(self):
        log = KotiBotActivityLog(self.path)
        record(log, 'on')
        record(log, 'off')
        with log.journal_file.open('a') as journal:
            journal.write('{"cut sh')
        again = KotiBotActivityLog(self.path)
        self.assertEqual(self.states(again), ['off', 'on'])
        self.assertFalse(again.journal_file.exists())
        self.assertIsNone(record(again, 'off'))

    def test_entries_already_in_the_history_are_not_doubled(self):
        log = KotiBotActivityLog(self.path)
        record(log, 'on')
        saved = log.journal_file.read_text()
        KotiBotActivityLog(self.path)
        log.journal_file.write_text(saved)
        self.assertEqual(self.states(KotiBotActivityLog(self.path)), ['on'])

    def test_a_full_journal_is_folded_into_the_history(self):
        log = KotiBotActivityLog(self.path)
        log.JOURNAL_LIMIT_BYTES = 1
        record(log, 'on')
        self.assertFalse(log.journal_file.exists())
        self.assertIn('"on"', self.path.read_text())

    def test_a_reset_signature_stays_reset(self):
        log = KotiBotActivityLog(self.path)
        record(log, 'on')
        log.reset_state_signature(deviceID='d1', kind='tapo_power')
        self.assertIsNotNone(record(KotiBotActivityLog(self.path), 'on'))


if __name__ == '__main__':
    unittest.main()
