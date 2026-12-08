import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / 'deploy'
spec = importlib.util.spec_from_file_location('update_compose', ROOT / 'stack/kotibot/update_compose.py')
update_compose = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update_compose)

OLD = """services:
  portal:
    image: x
    volumes:
    - /a:/a
  kotibot:
    image: kotibot:fae56d35acf3
    environment:
      TZ: America/New_York
      KOTIBOT_JELLYFIN_URL: http://172.18.0.1:8096
    volumes:
    - /srv/pi-server/config/kotibot/data:/data
    - /run/dbus/system_bus_socket:/run/dbus/system_bus_socket
  cloudflared:
    image: c
    environment:
      TZ: x
    volumes:
    - /z:/z
"""


class UpdateComposeTests(unittest.TestCase):
    def test_adds_what_is_missing_to_the_kotibot_service_only(self):
        new = update_compose.update(OLD, '78bd1c602b79')
        block = new[new.index('  kotibot:'):new.index('  cloudflared:')]
        self.assertIn('image: kotibot:78bd1c602b79', block)
        for key, value in update_compose.ENVIRONMENT:
            self.assertIn('      %s: %s' % (key, value), block)
        for mount in update_compose.VOLUMES:
            self.assertIn('    - ' + mount, block)
        self.assertIn('/run/dbus/system_bus_socket', block)
        self.assertEqual(new[new.index('  cloudflared:'):], OLD[OLD.index('  cloudflared:'):])
        self.assertEqual(new[:new.index('  kotibot:')], OLD[:OLD.index('  kotibot:')])

    def test_the_repo_compose_copy_carries_everything_the_script_adds(self):
        import yaml
        service = yaml.safe_load((ROOT / 'stack/docker-compose.yml').read_text())['services']['kotibot']
        for key, value in update_compose.ENVIRONMENT:
            self.assertEqual(str(service['environment'].get(key)), value, key)
        for mount in update_compose.VOLUMES:
            self.assertIn(mount, service['volumes'])

    def test_the_repo_compose_copy_trusts_the_paperless_lan_names(self):
        import yaml
        services = yaml.safe_load((ROOT / 'stack/docker-compose.yml').read_text())['services']
        self.assertEqual(services['paperless']['environment']['PAPERLESS_CSRF_TRUSTED_ORIGINS'].split(','),
                         ['https://192.168.4.90:8085', 'https://paperless.kotibot.lan',
                          'https://paperless.kotibot.app'])

    def test_calibre_web_is_published_to_the_bridge_gateway_once(self):
        old = OLD.replace('  kotibot:\n', '  calibre-web:\n    image: w\n  kotibot:\n')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertIn('  calibre-web:\n    ports:\n    - 172.18.0.1:8083:8083\n    image: w\n', new)
        self.assertEqual(update_compose.update(new, '78bd1c602b79'), new)

    def test_arcade_is_published_to_the_bridge_gateway_once_and_kotibot_is_pointed_at_it(self):
        old = OLD.replace('  kotibot:\n', '  arcade:\n    image: a\n    volumes:\n    - /d:/app/data\n  kotibot:\n')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertIn('  arcade:\n    ports:\n    - 172.18.0.1:8001:8000\n    image: a\n', new)
        self.assertIn('      KOTIBOT_ARCADE_URL: http://172.18.0.1:8001\n', new)
        self.assertEqual(update_compose.update(new, '78bd1c602b79'), new)

    def test_navidrome_is_published_to_the_bridge_gateway_once_and_kotibot_is_pointed_at_it(self):
        old = OLD.replace('  kotibot:\n', '  navidrome:\n    image: n\n  kotibot:\n')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertIn('  navidrome:\n    ports:\n    - 172.18.0.1:4533:4533\n    image: n\n', new)
        self.assertIn('      KOTIBOT_JUKEBOX_URL: http://172.18.0.1:4533\n', new)
        self.assertEqual(update_compose.update(new, '78bd1c602b79'), new)

    def test_jellyfin_gets_the_new_video_folders_once_and_read_only(self):
        old = OLD.replace('  kotibot:\n', '  jellyfin:\n    image: j\n    volumes:\n    - /srv/disk3/videos:/media/videos:ro\n  kotibot:\n')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertIn('    - /srv/disk3/videos:/media/videos:ro\n    - /srv/disk3/video-folders:/media/folders:ro\n  kotibot:\n', new)
        self.assertIn('      KOTIBOT_VIDEO_ROOTS: /library/videos=/media/videos,/library/folders=/media/folders\n', new)
        self.assertEqual(update_compose.update(new, '78bd1c602b79'), new)

    def test_the_stack_file_matches(self):
        import yaml
        services = yaml.safe_load((ROOT / 'stack/docker-compose.yml').read_text())['services']
        self.assertIn('172.18.0.1:8001:8000', services['arcade']['ports'])
        self.assertEqual(services['kotibot']['environment']['KOTIBOT_ARCADE_URL'], 'http://172.18.0.1:8001')
        self.assertIn('172.18.0.1:4533:4533', services['navidrome']['ports'])
        self.assertEqual(services['kotibot']['environment']['KOTIBOT_JUKEBOX_URL'], 'http://172.18.0.1:4533')

    def test_the_jobs_folder_is_mounted_read_only(self):
        new = update_compose.update(OLD, '78bd1c602b79')
        self.assertIn('      KOTIBOT_JOBS_DIR: /jobs\n', new)
        self.assertIn('    - /srv/disk1/kotibot/jobs:/jobs:ro\n', new)
        # Only pause state and waiting scripts are writable inside the read-only jobs folder.
        self.assertIn('    - /srv/disk1/kotibot/jobs/.state:/jobs/.state\n', new)
        self.assertIn('    - /srv/disk1/kotibot/jobs/.pending:/jobs/.pending\n', new)

    def test_docker_logging_is_off_and_logs_go_to_the_ssd(self):
        new = update_compose.update(OLD, '78bd1c602b79')
        block = new[new.index('  kotibot:'):new.index('  cloudflared:')]
        self.assertIn('      KOTIBOT_LOG_DIR: /logs\n', block)
        self.assertIn('    - /srv/disk1/kotibot/logs:/logs\n', block)
        self.assertIn('    logging:\n      driver: none\n', block)
        self.assertNotIn('logging:', new[new.index('  cloudflared:'):])

    def test_existing_logging_choice_is_left_alone(self):
        custom = OLD.replace('    volumes:\n    - /srv/pi-server/config/kotibot/data:/data',
                             '    logging:\n      driver: local\n    volumes:\n    - /srv/pi-server/config/kotibot/data:/data')
        new = update_compose.update(custom, '78bd1c602b79')
        self.assertEqual(new.count('logging:'), 1)
        self.assertIn('driver: local', new)

    def test_old_sd_card_paths_move_to_the_ssd_folder(self):
        old = OLD.replace('  cloudflared:\n    image: c\n',
                          '  cloudflared:\n    image: c\n    env_file:\n    - /srv/pi-server/config/kotibot/cloudflared.env\n')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertNotIn('/srv/pi-server/config/kotibot', new)
        self.assertIn('    - /srv/disk1/kotibot/data:/data\n', new)
        self.assertIn('    - /srv/disk1/kotibot/cloudflared.env\n', new)
        self.assertEqual(new.count('/srv/disk1/kotibot/data:/data'), 1)
        self.assertEqual(update_compose.update(new, '78bd1c602b79'), new)

    def test_the_script_refuses_to_switch_paths_before_the_copy_exists(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'docker-compose.yml'
            path.write_text(OLD)
            real = update_compose.os.path.isdir
            update_compose.os.path.isdir = lambda name: False
            try:
                with self.assertRaises(SystemExit) as raised:
                    update_compose.main(['update_compose.py', str(path), '78bd1c602b79'])
            finally:
                update_compose.os.path.isdir = real
            self.assertIn('copy', str(raised.exception))
            self.assertEqual(path.read_text(), OLD)

    def test_running_it_twice_changes_nothing_more(self):
        once = update_compose.update(OLD, '78bd1c602b79')
        self.assertEqual(update_compose.update(once, '78bd1c602b79'), once)

    def test_existing_entries_are_not_duplicated(self):
        partial = OLD.replace('    volumes:\n    - /srv/pi-server/config/kotibot/data:/data',
                              '    volumes:\n    - /srv/pi-server/config/kotibot/data:/data\n    - /srv/pi-server/config/site:/site')
        new = update_compose.update(partial, '78bd1c602b79')
        self.assertEqual(new.count('/srv/pi-server/config/site:/site'), 1)

    def test_bad_tag_or_missing_service_stops(self):
        with self.assertRaises(SystemExit):
            update_compose.update(OLD, 'latest')
        with self.assertRaises(SystemExit):
            update_compose.update('services:\n  a:\n    image: x\n', '78bd1c602b79')

    def test_values_under_the_old_product_name_are_renamed(self):
        old = OLD.replace('image: kotibot:', 'image: pivault-kotibot:').replace(
            '      TZ: America/New_York\n',
            '      TZ: America/New_York\n      KOTIBOT_PIVAULT_ROOT_CERT: /opt/pivault-pki/pivault-root.crt\n'
            '      KOTIBOT_PIVAULT_ADMIN_DIR: /data/pivault-admin\n'
            '      KOTIBOT_PIVAULT_CLIENTS: /data/pivault-clients\n').replace(
            '    - /run/dbus', '    - /srv/disk1/kotibot/pki:/opt/pivault-pki:ro\n    - /run/dbus')
        new = update_compose.update(old, '78bd1c602b79')
        self.assertIn('    image: kotibot:78bd1c602b79\n', new)
        self.assertIn('KOTIBOT_PIVAULT_ROOT_CERT: /opt/kotibot-pki/kotibot-root.crt\n', new)
        self.assertEqual(new.count(':/opt/kotibot-pki:ro'), 1)
        for gone in ('pivault-pki', 'pivault-root', '/data/pivault-', 'pivault-kotibot'):
            self.assertNotIn(gone, new)

    def test_repo_compose_file_already_matches(self):
        text = (ROOT / 'stack/docker-compose.yml').read_text()
        tag = text.split('image: kotibot:', 1)[1][:12]
        self.assertEqual(update_compose.update(text, tag), text)


if __name__ == '__main__':
    unittest.main()
