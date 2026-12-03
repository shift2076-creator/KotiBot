import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
import unittest.mock
from unittest import mock
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'subsystems/jobs'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'deploy/installer'))
import maintenance
import native
import configuration


class NativeConfigurationTests(unittest.TestCase):
    def plan(self, *, env=None, native_config=None, vault_settings=None, domain='https://vault.kotibot.lan'):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        data = root / 'vault-data'; data.mkdir()
        if vault_settings is not None:
            (data / 'config.json').write_text(json.dumps(vault_settings))
        if native_config is not None:
            (root / 'users').mkdir()
            (root / 'users/native.json').write_text(json.dumps(native_config))
        document = {'services': {'vaultwarden': {'image': 'existing-vault',
                    'environment': {'DOMAIN': domain, 'SIGNUPS_ALLOWED': 'false'}}}}
        container = {'Config': {'Env': ['DOMAIN=' + domain, *(env or [])],
                     'Labels': {'com.docker.compose.service': 'vaultwarden'}}}
        return native.vault_configuration(document, container, root, data)

    def test_new_private_admin_connection_keeps_existing_registration_and_image(self):
        plan = self.plan()
        service = plan['document']['services']['vaultwarden']
        self.assertEqual(service['image'], 'existing-vault')
        self.assertEqual(service['environment']['SIGNUPS_ALLOWED'], 'false')
        self.assertTrue(plan['needs_restart']); self.assertTrue(plan['protect_admin'])
        saved = next(json.loads(v) for k, v in plan['files'].items() if k.name == 'native.json')
        self.assertEqual(saved['vaultwarden']['origin'], 'http://vaultwarden:80')
        self.assertGreater(len(saved['vaultwarden']['admin_token']), 50)

    def test_ip_domain_is_recreated_on_the_lan_name(self):
        plan = self.plan(domain='https://192.168.4.90:8448')
        self.assertEqual(plan['document']['services']['vaultwarden']['environment']['DOMAIN'], 'https://vault.kotibot.lan')
        self.assertEqual(plan['public_url'], 'https://vault.kotibot.lan')
        self.assertTrue(plan['needs_restart'])

    def test_existing_raw_admin_is_preserved_without_restart_or_public_route_change(self):
        plan = self.plan(env=['ADMIN_TOKEN=existing-fixture-admin'])
        saved = next(json.loads(v) for k, v in plan['files'].items() if k.name == 'native.json')
        self.assertEqual(saved['vaultwarden']['admin_token'], 'existing-fixture-admin')
        self.assertFalse(plan['needs_restart']); self.assertFalse(plan['protect_admin'])

    def test_existing_hashed_token_is_not_replaced(self):
        with self.assertRaisesRegex(ValueError, 'will not reset'):
            self.plan(env=['ADMIN_TOKEN=$argon2id$fixture'])

    def test_smtp_vault_is_not_silently_reconfigured(self):
        with self.assertRaisesRegex(ValueError, 'SMTP-disabled'):
            self.plan(env=['SMTP_HOST=mail.example.com'])

    def test_existing_native_json_is_retained_on_reinstall(self):
        plan = self.plan(env=['ADMIN_TOKEN=$argon2id$fixture'], native_config={
            'vaultwarden': {'admin_token': 'retained-raw-fixture', 'private_admin': True},
            'public_urls': {'videos': 'https://video.example.com'}, 'jellyfin': {'api_key': 'retained'}})
        saved = next(json.loads(v) for k, v in plan['files'].items() if k.name == 'native.json')
        self.assertEqual(saved['jellyfin']['api_key'], 'retained')
        self.assertEqual(saved['public_urls']['videos'], 'https://video.example.com')
        self.assertTrue(plan['protect_admin'])

    def test_a_configured_calendar_gets_its_address_and_keeps_one_already_set(self):
        for saved_urls, expected in (({}, configuration.CALENDAR_URL),
                                     ({'radicale': 'https://cal.example.com'}, 'https://cal.example.com')):
            plan = self.plan(native_config={'radicale': {'users_file': '/radicale-config/users'},
                                            'public_urls': dict(saved_urls)})
            saved = next(json.loads(v) for k, v in plan['files'].items() if k.name == 'native.json')
            self.assertEqual(saved['public_urls']['radicale'], expected)

    def test_a_configured_photos_service_gets_its_address(self):
        plan = self.plan(native_config={'lychee': {'origin': 'http://lychee:8000'}})
        saved = next(json.loads(v) for k, v in plan['files'].items() if k.name == 'native.json')
        self.assertEqual(saved['public_urls']['photos'], configuration.PHOTOS_URL)
        self.assertNotIn('radicale', saved['public_urls'])

    def test_private_admin_block_is_idempotent(self):
        source = 'https://192.168.4.90:8448 {\n tls internal\n reverse_proxy vaultwarden:80\n}\n'
        first = configuration.private_vault_admin(source, configuration.VAULT_SITE)
        self.assertEqual(first, configuration.private_vault_admin(first, configuration.VAULT_SITE))
        self.assertIn('path /admin /admin/*', first)
        self.assertIn('reverse_proxy vaultwarden:80', first)


class BuiltInJobTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2] / 'subsystems/jobs/builtin'

    def test_every_built_in_job_is_complete(self):
        names = sorted(path.name for path in self.ROOT.iterdir())
        self.assertEqual(names, ['client-downloads', 'kotibot-client-downloads', 'music', 'video', 'wikimedia-music'])
        orders = []
        for name in names:
            definition = json.loads((self.ROOT / name / 'job.json').read_text())
            self.assertTrue(definition['name'] and definition['description'], name)
            orders.append(definition['order'])
            run = self.ROOT / name / 'run'
            self.assertTrue(run.read_text().startswith('#!/bin/sh\n'), name)
            self.assertTrue(os.access(run, os.X_OK), name)
        self.assertEqual(len(set(orders)), len(orders))

    def test_the_wikimedia_batch_runs_as_snx_not_root(self):
        run = (self.ROOT / 'wikimedia-music/run').read_text()
        self.assertIn('runuser -u snx', run)
        self.assertTrue((self.ROOT / 'wikimedia-music/batch.py').is_file())


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        (self.root / '.pending/mine').mkdir(parents=True)
        (self.root / '.pending/mine/run').write_text('#!/bin/sh\necho hi\n')
        (self.root / '.pending/mine/job.json').write_text(json.dumps({'name': 'Mine', 'description': 'd', 'order': 100}))
        self.lines = []
        self.owners = []
        patcher = mock.patch.object(maintenance.os, 'chown', lambda path, uid, gid: self.owners.append((Path(path).name, uid, gid)))
        patcher.start()
        self.addCleanup(patcher.stop)
        pwd_patch = mock.patch.object(maintenance.pwd, 'getpwnam', lambda name: mock.Mock(pw_uid=1000, pw_gid=1000))
        pwd_patch.start()
        self.addCleanup(pwd_patch.stop)

    def test_approving_shows_the_script_then_moves_it_owned_by_snx(self):
        done = maintenance.approve('mine', self.root, ask=lambda prompt: 'mine', out=self.lines.append)
        self.assertTrue(done)
        self.assertIn('echo hi', '\n'.join(self.lines))
        self.assertTrue((self.root / 'mine/run').is_file())
        self.assertFalse((self.root / '.pending/mine').exists())
        self.assertEqual({(name, uid) for name, uid, _ in self.owners}, {('mine', 1000), ('run', 1000), ('job.json', 1000)})
        self.assertEqual(os.stat(self.root / 'mine/run').st_mode & 0o777, 0o750)

    def test_a_wrong_answer_changes_nothing(self):
        self.assertFalse(maintenance.approve('mine', self.root, ask=lambda prompt: 'yes', out=self.lines.append))
        self.assertTrue((self.root / '.pending/mine/run').is_file())
        self.assertFalse((self.root / 'mine').exists())

    def test_it_refuses_symlinks_odd_ids_and_existing_jobs(self):
        (self.root / '.pending/linked').mkdir()
        (self.root / '.pending/linked/run').symlink_to('/etc/passwd')
        (self.root / '.pending/linked/job.json').write_text('{}')
        for job_id in ('linked', '../x', 'missing'):
            with self.assertRaises(SystemExit):
                maintenance.approve(job_id, self.root, ask=lambda prompt: job_id, out=self.lines.append)
        (self.root / 'mine').mkdir()
        with self.assertRaises(SystemExit):
            maintenance.approve('mine', self.root, ask=lambda prompt: 'mine', out=self.lines.append)

    def test_list_and_reject(self):
        self.assertEqual(maintenance.list_pending(self.root, out=self.lines.append), ['mine'])
        maintenance.reject('mine', self.root, out=self.lines.append)
        self.assertEqual(maintenance.list_pending(self.root, out=self.lines.append), [])


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name) / 'jobs'
        self.root.mkdir()
        self.config = Path(self.folder.name) / 'maintenance.json'
        self.config.write_text('{}')

    def job(self, name, order=100, enabled=True, executable=True):
        folder = self.root / name
        folder.mkdir()
        (folder / 'job.json').write_text(json.dumps({'name': name.title(), 'order': order}))
        (folder / 'run').write_text('#!/bin/sh\nexit 0\n')
        (folder / 'run').chmod(0o755 if executable else 0o644)
        if not enabled:
            (self.root / '.state').mkdir(exist_ok=True)
            (self.root / '.state' / (name + '.json')).write_text('{"enabled": false}')
        return folder

    def execute(self, run, offline=False):
        publish = Mock()
        result = maintenance.main(run=run, publish=publish, config_path=self.config, offline=lambda: offline,
                                  jobs_root=self.root)
        return result, publish

    def ran(self, run):
        return [call.args[0][-1].split('/')[-2] for call in run.call_args_list]

    def request(self, name):
        (self.root / '.state').mkdir(exist_ok=True)
        (self.root / '.state' / name).write_text('ignored')

    def requested(self, run, offline=False):
        return maintenance.run_requested(run=run, publish=Mock(), config_path=self.config,
                                         offline=lambda: offline, jobs_root=self.root)

    def test_run_now_runs_only_the_asked_job_even_when_paused(self):
        self.job('music', enabled=False)
        self.job('video')
        self.request('music.run')
        run = Mock(return_value=SimpleNamespace(returncode=0))
        self.assertEqual(self.requested(run), 0)
        self.assertEqual(self.ran(run), ['music'])
        self.assertEqual(list(self.root.glob('.state/*.run')), [])
        self.assertEqual((self.root / '.runs/.lock').stat().st_mode & 0o777, 0o600)

    def test_requests_that_cannot_run_are_still_removed(self):
        self.job('music')
        for name in ('nope.run', 'Bad Name.run'):
            self.request(name)
        (self.root / '.state/folder.run').mkdir()
        run = Mock()
        self.assertEqual(self.requested(run), 0)
        self.request('music.run')
        self.assertEqual(self.requested(run, offline=True), 0)
        run.assert_not_called()
        self.assertEqual(list(self.root.glob('.state/*.run')), [])

    def test_offline_mode_pauses_every_internet_job_without_notices(self):
        self.job('music')
        run = Mock(return_value=SimpleNamespace(returncode=1))
        result, publish = self.execute(run, offline=True)
        self.assertEqual(result, 0)
        run.assert_not_called()
        publish.assert_not_called()

    def test_offline_status_comes_from_the_portal_and_fails_open(self):
        def status(output, code=0):
            return Mock(return_value=SimpleNamespace(returncode=code, stdout=output))
        self.assertTrue(maintenance.offline_mode(status('on\n')))
        self.assertFalse(maintenance.offline_mode(status('off\n')))
        self.assertFalse(maintenance.offline_mode(status('', code=1)))
        self.assertFalse(maintenance.offline_mode(Mock(side_effect=OSError)))
        command = status('on\n')
        maintenance.offline_mode(command)
        self.assertEqual(command.call_args.args[0][-3:], ['manage.py', 'offline_mode', '--status'])

    def test_one_run_does_every_job_one_at_a_time_in_order(self):
        for name, order in (('video', 30), ('music', 20), ('clients', 10)):
            self.job(name, order)
        run = Mock(return_value=SimpleNamespace(returncode=0))
        result, publish = self.execute(run)
        self.assertEqual(result, 0)
        self.assertEqual(self.ran(run), ['clients', 'music', 'video'])
        publish.assert_not_called()
        record = json.loads((self.root / '.runs/music.json').read_text())
        self.assertEqual(record['result'], 'ok')
        self.assertTrue(record['finished'])

    def test_a_paused_job_is_skipped(self):
        self.job('music', 20, enabled=False)
        self.job('video', 30)
        run = Mock(return_value=SimpleNamespace(returncode=0))
        self.execute(run)
        self.assertEqual(self.ran(run), ['video'])
        self.assertFalse((self.root / '.runs/music.json').exists())

    def test_the_next_job_still_runs_when_one_fails(self):
        self.job('music', 20)
        self.job('video', 30)
        run = Mock(side_effect=[SimpleNamespace(returncode=1), SimpleNamespace(returncode=0)])
        result, publish = self.execute(run)
        self.assertEqual(result, 1)
        self.assertEqual(self.ran(run), ['music', 'video'])
        publish.assert_called_once_with('Music')
        self.assertEqual(json.loads((self.root / '.runs/music.json').read_text())['result'], 'failed')

    def test_a_timeout_is_a_failure_and_the_run_continues(self):
        self.job('music', 20)
        self.job('video', 30)
        run = Mock(side_effect=[subprocess.TimeoutExpired('run', 60), SimpleNamespace(returncode=0)])
        result, publish = self.execute(run)
        self.assertEqual(result, 1)
        self.assertEqual(self.ran(run), ['music', 'video'])
        publish.assert_called_once_with('Music')

    def test_a_job_that_is_not_root_owned_runs_as_snx_never_root(self):
        self.job('mine')
        run = Mock(return_value=SimpleNamespace(returncode=0))
        with unittest.mock.patch.object(maintenance, 'trusted', return_value=False):
            self.execute(run)
        command = run.call_args.args[0]
        self.assertEqual(command[:4], ['runuser', '-u', 'snx', '--'])
        self.assertEqual(run.call_args.kwargs['cwd'], self.root / 'mine')

    def test_a_trusted_built_in_job_runs_directly(self):
        self.job('music')
        run = Mock(return_value=SimpleNamespace(returncode=0))
        with unittest.mock.patch.object(maintenance, 'trusted', return_value=True):
            self.execute(run)
        self.assertEqual(run.call_args.args[0], [str(self.root / 'music/run')])

    def test_only_root_owned_unshared_files_run_as_root(self):
        folder = self.job('mine')
        with unittest.mock.patch.object(maintenance.Path, 'lstat') as lstat:
            lstat.return_value = SimpleNamespace(st_uid=0, st_mode=0o755)
            self.assertTrue(maintenance.trusted(folder / 'run'))
            lstat.return_value = SimpleNamespace(st_uid=0, st_mode=0o775)
            self.assertFalse(maintenance.trusted(folder / 'run'))
            lstat.return_value = SimpleNamespace(st_uid=1000, st_mode=0o755)
            self.assertFalse(maintenance.trusted(folder / 'run'))

    def test_folders_without_a_runnable_script_are_ignored(self):
        self.job('plain', executable=False)
        (self.root / 'Bad Name').mkdir()
        (self.root / '.state').mkdir()
        self.job('real')
        self.assertEqual([job['id'] for job in maintenance.discover(self.root)], ['real'])

    def test_an_unreadable_jobs_folder_is_reported(self):
        run = Mock()
        publish = Mock()
        result = maintenance.main(run=run, publish=publish, config_path=self.config, offline=lambda: False,
                                  jobs_root=self.root / 'missing')
        self.assertEqual(result, 1)
        publish.assert_called_once_with('jobs folder')


if __name__ == '__main__':
    unittest.main()
