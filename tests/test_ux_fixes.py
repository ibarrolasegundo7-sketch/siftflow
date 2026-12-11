from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from siftflow.core.matcher import matches_rule
from siftflow.core.models import Condition, ConditionType, Rule, WatchFolder
from siftflow.core.planner import expand_template
from siftflow.web.app import create_app

TOKEN = "test-token-0123456789abcdef"


class TestTemplateAndMatcherFixes(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_template_values_are_not_expanded_twice(self) -> None:
        src = self.base / "{name}.txt"
        src.write_text("x", encoding="utf-8")
        self.assertEqual(expand_template("Out/{stem}", src), "Out/{name}")

    def test_unknown_placeholders_are_kept(self) -> None:
        src = self.base / "a.txt"
        src.write_text("x", encoding="utf-8")
        self.assertEqual(expand_template("{unknown}/{ext}", src), "{unknown}/txt")

    def test_multi_part_extension_matches(self) -> None:
        f = self.base / "backup.tar.gz"
        f.write_text("x", encoding="utf-8")
        rule = Rule(
            name="r",
            folder_id="f",
            conditions=[Condition(type=ConditionType.EXTENSION, value="tar.gz")],
        )
        self.assertTrue(matches_rule(f, rule))
        rule_gz = Rule(name="r", folder_id="f", conditions=[Condition(type=ConditionType.EXTENSION, value=".GZ")])
        self.assertTrue(matches_rule(f, rule_gz))
        rule_zip = Rule(name="r", folder_id="f", conditions=[Condition(type=ConditionType.EXTENSION, value="zip")])
        self.assertFalse(matches_rule(f, rule_zip))

    def test_blank_condition_value_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            Condition(type=ConditionType.NAME_CONTAINS, value="   ")

    def test_blank_names_are_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            Rule(name="", folder_id="f")
        with self.assertRaises(ValidationError):
            WatchFolder(name="", path="/tmp")


class TestWebFixes(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.app = create_app(db_path=self.base / "data" / "siftflow.db", api_token=TOKEN)
        self.client = TestClient(self.app)
        self.headers = {"X-SiftFlow-Token": TOKEN}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ipv6_loopback_host_header_is_accepted(self) -> None:
        res = self.client.get("/api/health", headers={"host": "[::1]:8765"})
        self.assertEqual(res.status_code, 200)

    def test_foreign_host_header_is_rejected(self) -> None:
        res = self.client.get("/api/health", headers={"host": "evil.example:8765"})
        self.assertEqual(res.status_code, 403)

    def test_folder_path_pointing_to_a_file_is_rejected(self) -> None:
        f = self.base / "file.txt"
        f.write_text("x", encoding="utf-8")
        res = self.client.post("/api/folders", headers=self.headers, json={"name": "F", "path": str(f)})
        self.assertEqual(res.status_code, 400)

    def test_rule_edit_keeps_id_and_created_at(self) -> None:
        watch = self.base / "Watch"
        watch.mkdir()
        folder = self.client.post("/api/folders", headers=self.headers, json={"name": "W", "path": str(watch)}).json()
        payload = {
            "name": "PDFs",
            "folder_id": folder["id"],
            "conditions": [{"type": "extension", "value": "pdf"}],
            "actions": [{"type": "move", "target": "Docs"}],
        }
        created = self.client.post("/api/rules", headers=self.headers, json=payload).json()
        edited = self.client.post(
            "/api/rules",
            headers=self.headers,
            json={**payload, "id": created["id"], "name": "PDFs v2", "enabled": False, "created_at": "2000-01-01"},
        ).json()
        self.assertEqual(edited["id"], created["id"])
        self.assertEqual(edited["created_at"], created["created_at"])
        rules = self.client.get("/api/rules", headers=self.headers).json()
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["name"], "PDFs v2")
        self.assertFalse(rules[0]["enabled"])

    def test_history_limit_is_clamped(self) -> None:
        self.assertEqual(self.client.get("/api/history?limit=-5", headers=self.headers).status_code, 200)


class TestCliImportErrors(unittest.TestCase):
    def test_invalid_json_import_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "siftflow.cli", "--db", str(Path(tmp) / "x.db"), "import", str(bad)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Traceback", proc.stderr)

    def test_invalid_schema_import_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"rules": [{"name": "x"}]}), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "siftflow.cli", "--db", str(Path(tmp) / "x.db"), "import", str(bad)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
