import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask

from subsystems.jobs.jobs import MAX_FILE_BYTES, ROUTE, list_jobs, register_jobs_routes
from subsystems.network import site_settings
from subsystems.security.security_routes import request_policy


def client_for(path=None):
    app = Flask(__name__)
    register_jobs_routes(app, {"path": path} if path is not None else {})
    return app.test_client()


class JobsListTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def job(self, name, definition=None, last=None):
        folder = self.root / name
        folder.mkdir()
        if definition is not None:
            (folder / "job.json").write_text(json.dumps(definition))
        if last is not None:
            (folder / "last-run.json").write_text(json.dumps(last))
        return folder

    def test_lists_each_job_with_its_last_run(self):
        self.job("music", {"name": "Music", "description": "One recording per genre.",
                           "schedule": "Daily 03:00 America/New_York"},
                 {"started": "2026-11-20T03:00:00-05:00", "finished": "2026-11-20T03:09:00-05:00",
                  "result": "ok", "summary": "10 new"})
        self.job("cinema", {"name": "Cinema"}, {"result": "failed", "summary": "disk cap"})
        jobs = list_jobs(self.root)
        self.assertEqual([job["id"] for job in jobs], ["cinema", "music"])
        self.assertEqual(jobs[1]["schedule"], "Daily 03:00 America/New_York")
        self.assertEqual(jobs[1]["last_run"]["result"], "ok")
        self.assertEqual(jobs[0]["last_run"]["result"], "failed")

    def test_the_runner_files_beside_the_folders_are_read(self):
        self.job("music", {"name": "Music"})
        (self.root / ".runs").mkdir()
        (self.root / ".state").mkdir()
        (self.root / ".runs" / "music.json").write_text(json.dumps({"result": "ok", "summary": "3 new"}))
        (self.root / ".state" / "music.json").write_text(json.dumps({"enabled": False}))
        self.job("video", {"name": "Video"})
        jobs = {job["id"]: job for job in list_jobs(self.root)}
        self.assertEqual([job["id"] for job in list_jobs(self.root)], ["music", "video"])
        self.assertEqual(jobs["music"]["last_run"]["summary"], "3 new")
        self.assertFalse(jobs["music"]["enabled"])
        self.assertTrue(jobs["video"]["enabled"])

    def test_a_job_that_has_never_run_still_appears(self):
        self.job("news", {"name": "News"})
        [job] = list_jobs(self.root)
        self.assertEqual(job["last_run"], {"started": "", "finished": "", "result": "unknown", "summary": ""})

    def test_unreadable_files_hide_their_field_not_the_list(self):
        folder = self.job("broken")
        (folder / "job.json").write_text("{not json")
        (folder / "last-run.json").write_text(json.dumps(["not", "an", "object"]))
        self.job("fine", {"name": "Fine"}, {"result": "ok"})
        jobs = {job["id"]: job for job in list_jobs(self.root)}
        self.assertEqual(jobs["broken"]["name"], "broken")
        self.assertEqual(jobs["broken"]["last_run"]["result"], "unknown")
        self.assertEqual(jobs["fine"]["last_run"]["result"], "ok")

    def test_an_unknown_result_word_is_not_passed_through(self):
        self.job("odd", {"name": "Odd"}, {"result": "<script>"})
        self.assertEqual(list_jobs(self.root)[0]["last_run"]["result"], "unknown")

    def test_long_text_is_cut_and_oversized_files_are_ignored(self):
        self.job("long", {"name": "N" * 500, "description": "D" * 5000}, {"summary": "S" * 5000})
        big = self.job("big")
        (big / "job.json").write_text(json.dumps({"name": "x", "pad": "p" * MAX_FILE_BYTES}))
        jobs = {job["id"]: job for job in list_jobs(self.root)}
        self.assertEqual(len(jobs["long"]["name"]), 80)
        self.assertEqual(len(jobs["long"]["description"]), 300)
        self.assertEqual(len(jobs["long"]["last_run"]["summary"]), 300)
        self.assertEqual(jobs["big"]["name"], "big")

    def test_symlinks_and_odd_names_are_skipped(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "job.json").write_text(json.dumps({"name": "Outside"}))
        (self.root / "linked").symlink_to(outside.name)
        real = self.job("real", {"name": "Real"})
        (real / "last-run.json").symlink_to(Path(outside.name) / "job.json")
        (self.root / "Bad Name").mkdir()
        (self.root / "file.txt").write_text("x")
        jobs = list_jobs(self.root)
        self.assertEqual([job["id"] for job in jobs], ["real"])
        self.assertEqual(jobs[0]["last_run"]["result"], "unknown")

    def test_a_missing_directory_is_unavailable(self):
        self.assertIsNone(list_jobs(self.root / "nope"))


class JobsRouteTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def test_unavailable_without_a_directory(self):
        with mock.patch.dict(os.environ, {"KOTIBOT_JOBS_DIR": ""}):
            reply = client_for().get(ROUTE)
        self.assertEqual(reply.get_json(), {"ok": True, "available": False})
        self.assertEqual(client_for(str(self.root / "nope")).get(ROUTE).get_json(),
                         {"ok": True, "available": False})

    def test_lists_jobs_and_reports_the_internet_jobs_switch(self):
        (self.root / "music").mkdir()
        (self.root / "music" / "job.json").write_text(json.dumps({"name": "Music"}))
        settings = self.root.parent / (self.root.name + "-settings.json")
        settings.write_text(json.dumps({"offline_mode": True}))
        self.addCleanup(settings.unlink)
        with mock.patch.dict(os.environ, {site_settings.PATH_ENVIRONMENT: str(settings)}):
            body = client_for(str(self.root)).get(ROUTE).get_json()
        self.assertTrue(body["available"])
        self.assertEqual(body["internet_jobs"], "paused")
        self.assertEqual(body["jobs"][0]["name"], "Music")

    def test_internet_jobs_is_unknown_when_no_settings_file_is_named(self):
        with mock.patch.dict(os.environ, {site_settings.PATH_ENVIRONMENT: ""}):
            body = client_for(str(self.root)).get(ROUTE).get_json()
        self.assertEqual(body["internet_jobs"], "unknown")

    def test_read_only_and_behind_the_dashboard_session(self):
        self.assertEqual(client_for(str(self.root)).post(ROUTE, json={}).status_code, 405)
        self.assertEqual(request_policy("GET", ROUTE), "admin")


class JobsControlTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        (self.root / "music").mkdir()
        (self.root / "music/job.json").write_text(json.dumps({"name": "Music"}))
        (self.root / ".state").mkdir()
        (self.root / ".pending").mkdir()
        self.client = client_for(str(self.root))

    SCRIPT = "#!/bin/sh\necho hello\n"

    def submit(self, **fields):
        body = {"name": "Backup notes", "description": "Copies notes.", "script": self.SCRIPT}
        body.update(fields)
        return self.client.post("/api/jobs/submit", json=body)

    def test_pause_and_resume_write_the_state_file(self):
        self.assertEqual(self.client.post("/api/jobs/music/enabled", json={"enabled": False}).status_code, 200)
        state = json.loads((self.root / ".state/music.json").read_text())
        self.assertEqual(state, {"enabled": False})
        body = self.client.get(ROUTE).get_json()
        self.assertFalse(body["jobs"][0]["enabled"])
        self.client.post("/api/jobs/music/enabled", json={"enabled": True})
        self.assertTrue(self.client.get(ROUTE).get_json()["jobs"][0]["enabled"])

    def test_pause_refuses_unknown_jobs_bad_values_and_odd_ids(self):
        self.assertEqual(self.client.post("/api/jobs/nope/enabled", json={"enabled": False}).status_code, 404)
        self.assertEqual(self.client.post("/api/jobs/music/enabled", json={"enabled": "no"}).status_code, 400)
        self.assertEqual(self.client.post("/api/jobs/..%2Fx/enabled", json={"enabled": False}).status_code, 404)
        self.assertFalse(list((self.root / ".state").iterdir()))

    def test_run_now_leaves_one_empty_request_for_the_host(self):
        self.assertEqual(self.client.post("/api/jobs/music/run").status_code, 403)
        (self.root / ".runs").mkdir(exist_ok=True)
        (self.root / ".runs/run-now-ready").write_text("")
        self.assertTrue(self.client.get(ROUTE).get_json()["controls"]["run"])
        self.assertEqual(self.client.post("/api/jobs/nope/run").status_code, 404)
        self.assertEqual(self.client.post("/api/jobs/music/run").status_code, 202)
        self.assertEqual((self.root / ".state/music.run").read_bytes(), b"")
        self.assertTrue(self.client.get(ROUTE).get_json()["jobs"][0]["requested"])
        self.assertEqual(self.client.post("/api/jobs/music/run").status_code, 409)
        (self.root / ".state/music.run").unlink()
        with mock.patch("subsystems.jobs.jobs.internet_jobs_state", return_value="paused"):
            self.assertEqual(self.client.post("/api/jobs/music/run").status_code, 403)
        self.assertFalse((self.root / ".state/music.run").exists())

    def test_controls_are_off_and_refused_without_writable_folders(self):
        (self.root / ".state").rmdir()
        (self.root / ".pending").rmdir()
        body = self.client.get(ROUTE).get_json()
        self.assertEqual(body["controls"], {"pause": False, "submit": False, "run": False})
        self.assertEqual(self.client.post("/api/jobs/music/enabled", json={"enabled": False}).status_code, 403)
        self.assertEqual(self.submit().status_code, 403)

    def test_a_submitted_script_waits_and_never_becomes_a_job(self):
        reply = self.submit()
        self.assertEqual(reply.status_code, 201)
        self.assertEqual(reply.get_json()["id"], "backup-notes")
        waiting = self.root / ".pending/backup-notes"
        self.assertEqual((waiting / "run").read_text(), self.SCRIPT)
        self.assertEqual(os.stat(waiting / "run").st_mode & 0o777, 0o750)
        definition = json.loads((waiting / "job.json").read_text())
        self.assertEqual((definition["name"], definition["order"]), ("Backup notes", 100))
        self.assertFalse((self.root / "backup-notes").exists())
        body = self.client.get(ROUTE).get_json()
        self.assertEqual([j["id"] for j in body["jobs"]], ["music"])
        self.assertEqual(body["pending"], [{"id": "backup-notes", "name": "Backup notes", "description": "Copies notes."}])

    def test_bad_scripts_are_refused(self):
        for script in ("", "echo hi\n", "#!/usr/bin/perl\n", "#!/bin/sh\n\x00", "#!/bin/sh\n" + "x" * 70000):
            self.assertEqual(self.submit(script=script).status_code, 400, script[:12])
        self.assertEqual(self.submit(name="!!!").status_code, 400)
        self.assertEqual(self.submit(script=None).status_code, 400)
        self.assertFalse(list((self.root / ".pending").iterdir()))

    def test_a_name_in_use_is_refused(self):
        self.assertEqual(self.submit(name="Music").status_code, 409)
        self.assertEqual(self.submit().status_code, 201)
        self.assertEqual(self.submit().status_code, 409)

    def test_waiting_scripts_are_capped_and_can_be_discarded(self):
        for number in range(16):
            self.assertEqual(self.submit(name="job %d" % number).status_code, 201)
        self.assertEqual(self.submit(name="one more").status_code, 403)
        self.assertEqual(self.client.post("/api/jobs/pending/job-3/discard").status_code, 200)
        self.assertFalse((self.root / ".pending/job-3").exists())
        self.assertEqual(self.client.post("/api/jobs/pending/job-3/discard").status_code, 404)
        self.assertEqual(self.client.post("/api/jobs/pending/music/discard").status_code, 404)

    def test_the_controls_sit_behind_the_dashboard_session(self):
        for path in ("/api/jobs/music/enabled", "/api/jobs/submit", "/api/jobs/pending/x/discard"):
            self.assertEqual(request_policy("POST", path), "admin", path)


if __name__ == "__main__":
    unittest.main()
