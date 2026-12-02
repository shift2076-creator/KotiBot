import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    'music_tag', Path(__file__).resolve().parents[2] / 'subsystems/jobs/builtin/wikimedia-music/tag.py')
tag = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tag)

JUKEBOX = {'item': {'title': 'Rhapsodie hongroise no. 2', 'date': '1905-06-14', 'recording_date': '1905-06-14',
                    'contributor_names': ["Sousa's Band -- Musical Group -- Musical Group",
                                          'Liszt, Franz -- Composer -- Composer',
                                          'Clarke, Herbert L. -- Conductor -- Conductor']}}


class PureTests(unittest.TestCase):
    def test_cutoff_moves_with_the_year(self):
        self.assertEqual(tag.cutoff_year(2026), 1925)
        self.assertEqual(tag.cutoff_year(2027), 1926)

    def test_identifier_gives_title_and_artist(self):
        self.assertEqual(tag.from_identifier('78_det-var-sig-humleranken_edith-oldrup-pedersen_gbia7002468b'),
                         ('Det Var Sig Humleranken', 'Edith Oldrup Pedersen'))
        self.assertEqual(tag.from_identifier('78_dog-kennel-2-sheep_gbia0034017b'), ('Dog Kennel 2 Sheep', ''))
        self.assertEqual(tag.from_identifier('01StckgoldMignon')[1], '')

    def test_internet_archive_prefers_its_own_metadata(self):
        meta = {'metadata': {'title': 'Chimes of Dunkirk', 'creator': ['A', 'B'], 'date': '1923-05'}}
        got = tag.internet_archive_tags('ia-georgeblood', '78_x_y_gbia1a', meta)
        self.assertEqual((got['title'], got['artist'], got['date']), ('Chimes of Dunkirk', 'A, B', '1923'))

    def test_internet_archive_falls_back_to_the_identifier_and_leaves_year_empty(self):
        got = tag.internet_archive_tags('ia-georgeblood', '78_dog-kennel_bob-smith_gbia0034017b', {'metadata': {}})
        self.assertEqual((got['title'], got['artist'], got['date']), ('Dog Kennel', 'Bob Smith', ''))

    def test_jukebox_names_performer_and_composer_apart(self):
        got = tag.jukebox_tags(JUKEBOX)
        self.assertEqual(got['artist'], "Sousa's Band")
        self.assertEqual(got['composer'], 'Franz Liszt')
        self.assertEqual(got['date'], '1905')

    def test_destination_is_safe_and_never_overwrites(self):
        tags = {'artist': 'AC/DC: "x"', 'album': 'A', 'title': 'T?'}
        first = tag.destination('/m', tags, taken=lambda p: False)
        self.assertEqual(first, '/m/AC_DC_ _x_/A/T_.mp3')
        second = tag.destination('/m', tags, taken=lambda p: p == first)
        self.assertEqual(second, '/m/AC_DC_ _x_/A/T_ (2).mp3')
        self.assertEqual(tag.destination('/m', {}, taken=lambda p: False), '/m/Unknown Artist/Unknown Album/Untitled.mp3')

    def test_folder_uses_the_first_of_several_artists(self):
        got = tag.destination('/m', {'artist': 'A B;C D;E', 'album': 'X', 'title': 'T'}, taken=lambda p: False)
        self.assertEqual(got, '/m/A B/X/T.mp3')

    def test_status(self):
        self.assertEqual(tag.status_of(1925, 2026), 'public-domain')
        self.assertEqual(tag.status_of(1926, 2026), 'after-1925')
        self.assertEqual(tag.status_of(None, 2026), 'undated')


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs ffmpeg')
class FileTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        for lane, name in (('ia-georgeblood', '78_dog-kennel_bob-smith_gbia0034017b.mp3'),
                           ('National-Jukebox', 'jukebox-118010_1.mp3')):
            (self.root / lane).mkdir()
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc', '-t', '1',
                            '-q:a', '9', str(self.root / lane / name)], check=True)
        self.report = self.root / 'report.tsv'
        self.calls = []

    def get(self, url):
        self.calls.append(url)
        if 'loc.gov' in url:
            return JUKEBOX
        return {'metadata': {'title': 'Dog Kennel', 'creator': 'Bob Smith', 'date': '1931'}}

    def run_tags(self, **options):
        return tag.main(str(self.root), str(self.report), get=self.get, pause=0, log=lambda *_: None, **options)

    def test_tags_files_files_them_by_artist_and_album_and_reports_rights(self):
        self.assertEqual(self.run_tags(limit=None), 0)
        sousa = self.root / "Sousa's Band/National Jukebox (Library of Congress)/Rhapsodie hongroise no. 2.mp3"
        smith = self.root / 'Bob Smith/George Blood 78 RPM (Internet Archive)/Dog Kennel.mp3'
        self.assertTrue(sousa.is_file() and smith.is_file())
        self.assertEqual(tag.read_tags(str(sousa))['artist'], "Sousa's Band")
        self.assertEqual(os.listdir(self.root / 'ia-georgeblood'), [])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.run_tags(limit=None), 0)
        self.assertEqual(len(self.calls), 2)
        ledger = json.loads((self.root / '.organized.json').read_text())
        self.assertEqual(sorted(ledger), ['National-Jukebox/jukebox-118010_1.mp3',
                                          'ia-georgeblood/78_dog-kennel_bob-smith_gbia0034017b.mp3'])
        report = self.report.read_text()
        self.assertIn('Bob Smith\tDog Kennel\t1931\tafter-1925', report)
        self.assertIn("Sousa's Band\tRhapsodie hongroise no. 2\t1905\tpublic-domain", report)

    def test_existing_tags_with_album_equal_to_title_are_grouped_by_collection(self):
        path = self.root / 'ia-georgeblood/78_dog-kennel_bob-smith_gbia0034017b.mp3'
        tag.write_tags(str(path), {'title': 'Dog Kennel', 'artist': 'Bob Smith;Ann', 'album': 'Dog Kennel', 'date': '1920'})
        self.run_tags(limit=None)
        self.assertTrue((self.root / 'Bob Smith/George Blood 78 RPM (Internet Archive)/Dog Kennel.mp3').is_file())
        self.assertEqual(len(self.calls), 1)

    def test_dry_run_changes_nothing(self):
        self.run_tags(limit=None, dry_run=True)
        name = self.root / 'ia-georgeblood/78_dog-kennel_bob-smith_gbia0034017b.mp3'
        self.assertEqual(tag.read_tags(str(name)), {})
        self.assertFalse((self.root / 'Bob Smith').exists())
        self.assertFalse(self.report.exists())

    def test_limit_stops_after_that_many(self):
        self.run_tags(limit=1)
        self.assertEqual(len(self.calls), 1)

    def test_five_failed_lookups_in_a_row_stop_the_run(self):
        def fail(url):
            raise OSError('down')
        for i in range(6):
            (self.root / 'ia-78rpm').mkdir(exist_ok=True)
            shutil.copy(self.root / 'ia-georgeblood/78_dog-kennel_bob-smith_gbia0034017b.mp3', self.root / 'ia-78rpm' / ('a%d.mp3' % i))
        self.assertEqual(tag.main(str(self.root), str(self.report), get=fail, pause=0, log=lambda *_: None), 1)
