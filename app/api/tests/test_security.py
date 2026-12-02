import http.client
from contextlib import closing
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import sysconfig
import tempfile
import time
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import load_workbook


XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class SecurityAndModerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.database = Path(cls.temp.name) / "test.db"
        with closing(sqlite3.connect(cls.database)) as db, db:
            db.execute("CREATE TABLE questions (id INTEGER PRIMARY KEY, category VARCHAR NOT NULL, text VARCHAR NOT NULL, options VARCHAR NOT NULL, correct_answer VARCHAR NOT NULL, active BOOLEAN NOT NULL)")
            db.execute("INSERT INTO questions VALUES (1, 'Legacy', 'Old question', 'Yes|No', 'Yes', 1)")
            db.execute("CREATE TABLE quiz_results (id INTEGER PRIMARY KEY, category VARCHAR NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL, completed_at DATETIME NOT NULL)")
            db.execute("INSERT INTO quiz_results VALUES (1, 'Legacy', 1, 1, '2000-01-01 00:00:00')")
        cls.env = os.environ.copy()
        cls.env["QUIZLY_DATABASE_URL"] = "sqlite:///" + str(cls.database).replace("\\", "/")
        cls.env["QUIZLY_SECURE_COOKIES"] = "false"
        cls.env.pop("QUIZLY_STATIC_DIR", None)
        for key in ("POPQUIZZLE_DATABASE_URL", "POPQUIZZLE_SECURE_COOKIES", "POPQUIZZLE_STATIC_DIR"):
            cls.env.pop(key, None)
        source_dir = str(Path(__file__).resolve().parent.parent / "src")
        cls.env["PYTHONPATH"] = os.pathsep.join(filter(None, [source_dir, sysconfig.get_paths()["purelib"], cls.env.get("PYTHONPATH")]))
        cls.python = getattr(sys, "_base_executable", sys.executable)
        bootstrap = (
            "from unittest.mock import patch\n"
            "from popquizzle import manage\n"
            "with patch('builtins.input', return_value='owner-test'), "
            "patch('getpass.getpass', side_effect=['Strong-owner-password-1'] * 2):\n"
            "    raise SystemExit(manage.create_owner())\n"
        )
        cli = subprocess.run(
            [cls.python, "-c", bootstrap],
            text=True, capture_output=True, env=cls.env,
            timeout=30,
        )
        if cli.returncode:
            raise RuntimeError(f"Owner setup failed: {cli.stderr}")
        second = subprocess.run([cls.python, "-m", "popquizzle.manage", "create-owner"], text=True, capture_output=True, env=cls.env)
        if second.returncode == 0:
            raise RuntimeError("A second owner was allowed")
        cls.server, cls.port = cls.start_server(cls.env)

    @classmethod
    def start_server(cls, env):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = subprocess.Popen(
            [cls.python, "-m", "uvicorn", "popquizzle.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning", "--no-access-log"],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError(f"Server failed to start: {server.stdout.read().decode()}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    return server, port
            except OSError:
                time.sleep(0.1)
        server.terminate()
        server.wait(timeout=10)
        raise RuntimeError("Server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.server.stdout.close()
        cls.temp.cleanup()

    def call(self, method, path, body=None, cookie=None, csrf=None, origin=True, port=None, secure_origin=False):
        port = port or self.port
        headers = {}
        if body is not None:
            headers["Content-Type"] = XLSX_TYPE if isinstance(body, bytes) else "application/json"
        if origin:
            headers["Origin"] = origin if isinstance(origin, str) else f"{'https' if secure_origin else 'http'}://127.0.0.1:{port}"
        if cookie:
            headers["Cookie"] = cookie
        if csrf:
            headers["X-CSRF-Token"] = csrf
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            payload = body if isinstance(body, bytes) else json.dumps(body) if body is not None else None
            connection.request(method, path, payload, headers)
            response = connection.getresponse()
            raw = response.read()
            content_type = response.getheader("Content-Type", "")
            data = json.loads(raw) if raw and "application/json" in content_type else raw if XLSX_TYPE in content_type else raw.decode()
            return response.status, data, dict(response.getheaders())
        finally:
            connection.close()

    def test_authentication_migration_and_moderation(self):
        status, questions, _ = self.call("GET", "/api/questions")
        self.assertEqual(status, 200)
        self.assertEqual([q["text"] for q in questions], ["Old question"])
        self.assertEqual(questions[0]["difficulty"], "Easy")
        self.assertIsNone(self.call("GET", "/api/quiz/1")[1]["difficulty"])
        for path in ("/docs", "/redoc", "/openapi.json", "/api/admin/questions", "/api/admin/users"):
            self.assertEqual(self.call("GET", path)[0], 401, path)
        self.assertEqual(self.call("DELETE", "/api/questions/1")[0], 401)
        self.assertEqual(self.call("POST", "/api/auth/login", {"username": "owner-test", "password": "wrong"})[0], 401)
        self.assertEqual(self.call("POST", "/api/auth/login", {"username": "owner-test", "password": "Strong-owner-password-1"}, origin=False)[0], 403)

        payload = {"category": "New topic", "text": "Question?", "options": ["A", "B"], "correct_answer": "A", "initials": "AB"}
        status, pending, _ = self.call("POST", "/api/questions", payload)
        self.assertEqual(status, 201)
        self.assertNotIn("New topic", self.call("GET", "/api/categories")[1])
        self.assertEqual(self.call("GET", "/api/questions?category=New%20topic")[0], 404)
        self.assertEqual(self.call("POST", "/api/quiz/submit", {"category": "All topics", "answers": {str(pending["id"]): "A"}})[0], 422)

        status, session, headers = self.call("POST", "/api/auth/login", {"username": "OWNER-TEST", "password": "Strong-owner-password-1"})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", headers["set-cookie"])
        self.assertIn("SameSite=strict", headers["set-cookie"])
        cookie = headers["set-cookie"].split(";")[0]
        csrf = session["csrf_token"]
        self.assertEqual(self.call("GET", "/docs", cookie=cookie)[0], 200)
        status, schema, _ = self.call("GET", "/openapi.json", cookie=cookie)
        self.assertEqual((status, schema["info"]["title"]), (200, "PopQuizzle API"))
        self.assertEqual(self.call("POST", f"/api/admin/questions/{pending['id']}/approve", cookie=cookie)[0], 403)
        self.assertEqual(self.call("POST", f"/api/admin/questions/{pending['id']}/approve", cookie=cookie, csrf=csrf, origin=False)[0], 403)
        self.assertEqual(self.call("POST", f"/api/admin/questions/{pending['id']}/approve", cookie=cookie, csrf=csrf, origin="http://evil.example")[0], 403)
        self.assertEqual(self.call("GET", "/api/admin/questions", cookie=cookie)[1][0]["author_name"], "AB")

        edit = {"category": "New topic", "text": "Edited?", "options": ["A", "B"], "correct_answer": "B"}
        self.assertEqual(self.call("PUT", f"/api/questions/{pending['id']}", edit, cookie, csrf)[0], 200)
        self.assertEqual(self.call("POST", f"/api/admin/questions/{pending['id']}/approve", cookie=cookie, csrf=csrf)[0], 200)
        self.assertIn("New topic", self.call("GET", "/api/categories")[1])
        self.assertEqual(self.call("GET", "/api/questions?category=New%20topic")[1][0]["text"], "Edited?")
        result = self.call("POST", "/api/quiz/submit", {"category": "All topics", "answers": {"1": "Yes"}, "question_ids": [1]})
        self.assertEqual((result[1]["score"], result[1]["total"]), (1, 1))

        status, rejected, _ = self.call("POST", "/api/questions", {**payload, "category": "Rejected topic"})
        self.assertEqual(status, 201)
        self.assertEqual(self.call("POST", f"/api/admin/questions/{rejected['id']}/reject", cookie=cookie, csrf=csrf)[0], 200)
        self.assertNotIn("Rejected topic", self.call("GET", "/api/categories")[1])
        self.assertEqual(self.call("POST", f"/api/admin/questions/{rejected['id']}/approve", cookie=cookie, csrf=csrf)[0], 409)

        self.assertEqual(self.call("POST", "/api/admin/users", {"username": "helper", "password": "Strong-helper-password-1"}, cookie, csrf)[0], 201)
        status, helper, helper_headers = self.call("POST", "/api/auth/login", {"username": "helper", "password": "Strong-helper-password-1"})
        self.assertEqual(status, 200)
        helper_cookie = helper_headers["set-cookie"].split(";")[0]
        self.assertEqual(self.call("POST", "/api/admin/users", {"username": "extra", "password": "Strong-extra-password-1"}, helper_cookie, helper["csrf_token"])[0], 403)
        self.assertEqual(self.call("GET", "/api/admin/users", cookie=helper_cookie)[0], 403)
        self.assertEqual(self.call("DELETE", f"/api/questions/{pending['id']}", cookie=helper_cookie, csrf=helper["csrf_token"])[0], 204)
        self.assertNotIn("New topic", self.call("GET", "/api/categories")[1])
        self.assertEqual(self.call("POST", "/api/auth/logout", cookie=helper_cookie, csrf=helper["csrf_token"])[0], 204)
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=helper_cookie)[0], 401)
        for _ in range(5):
            self.assertEqual(self.call("POST", "/api/auth/login", {"username": "helper", "password": "wrong"})[0], 401)
        self.assertEqual(self.call("POST", "/api/auth/login", {"username": "helper", "password": "Strong-helper-password-1"})[0], 401)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE admin_sessions SET expires_at = '2000-01-01 00:00:00'")
        self.assertEqual(self.call("GET", "/api/auth/me", cookie=cookie)[0], 401)

    def test_difficulty_selection_submission_and_editing(self):
        payload = {"category": "Difficulty topic", "text": "Question?", "options": ["A", "B"], "correct_answer": "A", "initials": "AB", "difficulty": "Moderate"}
        self.assertEqual(self.call("POST", "/api/questions", {**payload, "difficulty": "Impossible"})[0], 422)
        status, pending, _ = self.call("POST", "/api/questions", payload)
        self.assertEqual((status, pending["difficulty"]), (201, "Moderate"))
        self.assertEqual(self.call("GET", "/api/questions?category=Difficulty%20topic&difficulty=Moderate")[0], 404)
        status, session, headers = self.call("POST", "/api/auth/login", {"username": "owner-test", "password": "Strong-owner-password-1"})
        self.assertEqual(status, 200)
        cookie, csrf = headers["set-cookie"].split(";")[0], session["csrf_token"]
        question_id = pending["id"]
        self.assertEqual(self.call("POST", f"/api/admin/questions/{question_id}/approve", cookie=cookie, csrf=csrf)[0], 200)
        self.assertEqual(self.call("GET", "/api/questions?category=Difficulty%20topic&difficulty=Easy")[0], 404)
        status, questions, _ = self.call("GET", "/api/questions?category=Difficulty%20topic&difficulty=Moderate")
        self.assertEqual((status, [q["id"] for q in questions]), (200, [question_id]))
        self.assertEqual(self.call("GET", "/api/questions?difficulty=Invalid")[0], 422)
        submission = {"category": "Difficulty topic", "question_ids": [question_id], "answers": {str(question_id): "A"}, "difficulty": "Hard"}
        self.assertEqual(self.call("POST", "/api/quiz/submit", submission)[0], 404)
        self.assertEqual(self.call("POST", "/api/quiz/submit", {"category": "All topics", "difficulty": "Easy", "question_ids": [1, question_id], "answers": {}})[0], 422)
        submission["difficulty"] = "Moderate"
        status, result, _ = self.call("POST", "/api/quiz/submit", submission)
        self.assertEqual((status, result["difficulty"], result["score"], result["total"]), (200, "Moderate", 1, 1))
        self.assertEqual(self.call("GET", "/api/quiz/history")[1][0]["difficulty"], "Moderate")
        edit = {"category": payload["category"], "text": payload["text"], "options": payload["options"], "correct_answer": payload["correct_answer"], "difficulty": "Hard"}
        self.assertEqual(self.call("PUT", f"/api/questions/{question_id}", edit, cookie, csrf)[1]["difficulty"], "Hard")
        del edit["difficulty"]
        self.assertEqual(self.call("PUT", f"/api/questions/{question_id}", edit, cookie, csrf)[1]["difficulty"], "Hard")
        self.assertEqual(self.call("GET", "/api/questions?category=Difficulty%20topic&difficulty=Moderate")[0], 404)
        self.assertEqual(self.call("GET", "/api/questions?category=Difficulty%20topic&difficulty=Hard")[1][0]["id"], question_id)

    def test_quiz_random_selection_and_question_limit(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO questions (category, text, options, correct_answer, active, status, difficulty) VALUES (?, ?, 'A|B', 'A', ?, ?, ?)",
                [("Selection topic", f"Easy {i}", 1, "approved", "Easy") for i in range(20)]
                + [("Selection topic", f"Hard {i}", 1, "approved", "Hard") for i in range(3)]
                + [("Selection topic", "Pending", 1, "pending", "Easy"),
                   ("Selection topic", "Inactive", 0, "approved", "Easy")]
                + [("Exactly fifteen", f"Question {i}", 1, "approved", "Moderate") for i in range(15)],
            )

        for path in ("/api/questions?difficulty=Easy", "/api/questions?category=Selection%20topic&difficulty=Easy"):
            sequences = []
            for _ in range(5):
                status, questions, headers = self.call("GET", path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["cache-control"], "no-store")
                self.assertEqual(len(questions), 15)
                self.assertEqual(len({q["id"] for q in questions}), 15)
                self.assertTrue(all(q["difficulty"] == "Easy" for q in questions))
                if "category=" in path:
                    self.assertTrue(all(q["category"] == "Selection topic" and q["text"].startswith("Easy ") for q in questions))
                sequences.append(tuple(q["id"] for q in questions))
            self.assertGreater(len(set(sequences)), 1)

        status, smaller, _ = self.call("GET", "/api/questions?category=Selection%20topic&difficulty=Hard")
        self.assertEqual(status, 200)
        self.assertEqual({q["text"] for q in smaller}, {"Hard 0", "Hard 1", "Hard 2"})
        self.assertEqual(self.call("GET", "/api/questions?category=Selection%20topic&difficulty=Moderate")[0], 404)

        _, selected, _ = self.call("GET", "/api/questions?category=Selection%20topic&difficulty=Easy")
        ids = [q["id"] for q in selected]
        payload = {"category": "Selection topic", "difficulty": "Easy", "question_ids": ids, "answers": {str(ids[0]): "A"}}
        status, result, _ = self.call("POST", "/api/quiz/submit", payload)
        self.assertEqual((status, result["score"], result["total"]), (200, 1, 15))
        self.assertEqual(self.call("POST", "/api/quiz/submit", {**payload, "question_ids": ids + [999999]})[0], 422)
        self.assertEqual(self.call("POST", "/api/quiz/submit", {**payload, "question_ids": ids[:-1] + [ids[0]]})[0], 422)
        self.assertEqual(self.call("POST", "/api/quiz/submit", {"category": "Selection topic", "difficulty": "Easy", "answers": {}})[0], 422)
        status, legacy_result, _ = self.call("POST", "/api/quiz/submit", {"category": "Exactly fifteen", "difficulty": "Moderate", "answers": {}})
        self.assertEqual((status, legacy_result["total"]), (200, 15))

    def test_secure_cookie_default(self):
        env = self.env.copy()
        env.pop("QUIZLY_SECURE_COOKIES")
        server, port = self.start_server(env)
        try:
            self.assertEqual(self.call("POST", "/api/auth/login", {"username": "owner-test", "password": "Strong-owner-password-1"}, port=port)[0], 403)
            status, _, headers = self.call(
                "POST", "/api/auth/login", {"username": "owner-test", "password": "Strong-owner-password-1"},
                port=port, secure_origin=True,
            )
            self.assertEqual(status, 200)
            self.assertIn("Secure", headers["set-cookie"])
        finally:
            server.terminate()
            server.wait(timeout=10)
            server.stdout.close()

    def test_rebranded_configuration_and_legacy_fallback(self):
        code = "import json, popquizzle.main as main; print(json.dumps([main.DATABASE_URL, main.SECURE_COOKIES, main.static_dir]))"
        env = self.env.copy()
        env["QUIZLY_DATABASE_URL"] = "sqlite:///old.db"
        env["QUIZLY_SECURE_COOKIES"] = "false"
        env["QUIZLY_STATIC_DIR"] = self.temp.name
        legacy = subprocess.run([self.python, "-c", code], env=env, text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(legacy.stdout), ["sqlite:///old.db", False, self.temp.name])

        env["POPQUIZZLE_DATABASE_URL"] = "sqlite:///new.db"
        env["POPQUIZZLE_SECURE_COOKIES"] = "true"
        env["POPQUIZZLE_STATIC_DIR"] = str(Path(self.temp.name).parent)
        renamed = subprocess.run([self.python, "-c", code], env=env, text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(renamed.stdout), ["sqlite:///new.db", True, str(Path(self.temp.name).parent)])

    def test_default_database_location_is_independent_of_working_directory(self):
        env = self.env.copy()
        env.pop("QUIZLY_DATABASE_URL", None)
        env.pop("POPQUIZZLE_DATABASE_URL", None)
        api_source = str(Path(__file__).resolve().parent.parent / "src")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import popquizzle.main as main; print(main.engine.url.database)"
        process = subprocess.run(
            [self.python, "-c", code, api_source], cwd=self.temp.name, env=env,
            text=True, capture_output=True, check=True,
        )
        self.assertEqual(Path(process.stdout.strip()), Path(__file__).resolve().parents[3] / "quizly.db")

    def test_import_authorization_preview_and_atomic_commit(self):
        template_path = "/api/admin/import-template"
        preview_path = "/api/admin/import/preview"
        import_path = "/api/admin/import"
        self.assertEqual(self.call("GET", template_path)[0], 401)
        self.assertEqual(self.call("POST", preview_path, b"not a workbook")[0], 401)
        self.assertEqual(self.call("POST", import_path, b"not a workbook")[0], 401)
        status, owner, headers = self.call("POST", "/api/auth/login", {"username": "owner-test", "password": "Strong-owner-password-1"})
        self.assertEqual(status, 200)
        owner_cookie = headers["set-cookie"].split(";")[0]
        self.assertEqual(self.call("POST", "/api/admin/users", {"username": "import-helper", "password": "Strong-helper-password-2"}, owner_cookie, owner["csrf_token"])[0], 201)
        status, admin, headers = self.call("POST", "/api/auth/login", {"username": "import-helper", "password": "Strong-helper-password-2"})
        self.assertEqual(status, 200)
        cookie = headers["set-cookie"].split(";")[0]
        csrf = admin["csrf_token"]
        status, template, headers = self.call("GET", template_path, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("popquizzle-question-template.xlsx", headers["content-disposition"])
        book = load_workbook(BytesIO(template))
        self.assertEqual(book["Questions"].cell(1, 11).value, "Difficulty")
        self.assertEqual(book["Questions"].data_validations.dataValidation[0].formula1, '"Easy,Moderate,Hard"')
        book["Questions"].delete_cols(11)
        old_template = BytesIO()
        book.save(old_template)
        book.close()
        status, error, _ = self.call("POST", preview_path, old_template.getvalue(), cookie, csrf)
        self.assertEqual(status, 422)
        self.assertIn("Difficulty", error["detail"])

        def workbook(rows):
            book = load_workbook(BytesIO(template))
            for row in rows:
                book["Questions"].append(row)
            output = BytesIO()
            book.save(output)
            book.close()
            return output.getvalue()

        row1 = ["Imported Topic", "First?", "Yes", "No", "Maybe", "Later", "Yes", "Jane", "Doe", None, "Easy"]
        row2 = ["Imported Topic", "Second?", "A", "B", "C", "D", "B", None, None, "JD", "Hard"]
        mixed = workbook([row1, [*row2[:6], "Wrong", *row2[7:]], ["Imported Topic", "=1+1", "A", "B", "C", "D", "A", None, None, "JD", "Moderate"], [*row2[:10], "Impossible"], [*row2[:10], None]])
        self.assertEqual(self.call("POST", preview_path, mixed, cookie=cookie)[0], 403)
        self.assertEqual(self.call("POST", import_path, mixed, cookie=cookie, csrf=csrf, origin="http://evil.example")[0], 403)
        status, preview, _ = self.call("POST", preview_path, mixed, cookie, csrf)
        self.assertEqual(status, 200)
        self.assertEqual([row["row"] for row in preview["rows"]], [2])
        self.assertEqual([row["row"] for row in preview["errors"]], [3, 4, 5, 6])
        self.assertEqual(self.call("POST", import_path, mixed, cookie, csrf)[0], 422)
        self.assertNotIn("Imported Topic", self.call("GET", "/api/categories")[1])

        valid = workbook([row1, row2])
        status, preview, _ = self.call("POST", preview_path, valid, cookie, csrf)
        self.assertEqual(status, 200)
        self.assertEqual([row["author_name"] for row in preview["rows"]], ["Jane Doe", "JD"])
        self.assertEqual([row["difficulty"] for row in preview["rows"]], ["Easy", "Hard"])
        self.assertEqual(preview["errors"], [])
        self.assertEqual(self.call("POST", import_path, valid, cookie, csrf)[:2], (201, {"imported": 2}))
        status, questions, _ = self.call("GET", "/api/questions?category=Imported%20Topic")
        self.assertEqual(status, 200)
        self.assertCountEqual([question["text"] for question in questions], ["First?", "Second?"])
        self.assertEqual([question["text"] for question in self.call("GET", "/api/questions?category=Imported%20Topic&difficulty=Hard")[1]], ["Second?"])
        self.assertEqual(len([question for question in self.call("GET", "/api/admin/questions?status=approved", cookie=cookie)[1] if question["category"] == "Imported Topic"]), 2)

        self.assertEqual(self.call("POST", preview_path, b"not an xlsx", cookie, csrf)[0], 422)
        self.assertEqual(self.call("POST", preview_path, {}, cookie, csrf)[0], 415)
        self.assertEqual(self.call("POST", preview_path, b"x" * (5 * 1024 * 1024), cookie, csrf)[0], 422)
        self.assertEqual(self.call("POST", preview_path, b"x" * (5 * 1024 * 1024 + 1), cookie, csrf)[0], 413)
        expanded = BytesIO()
        with ZipFile(expanded, "w", ZIP_DEFLATED) as archive:
            archive.writestr("large", b"a" * (25 * 1024 * 1024 + 1))
        self.assertEqual(self.call("POST", preview_path, expanded.getvalue(), cookie, csrf)[0], 413)

        limit = workbook([row1] * 1000)
        status, preview, _ = self.call("POST", preview_path, limit, cookie, csrf)
        self.assertEqual((status, len(preview["rows"]), len(preview["errors"])), (200, 1000, 0))
        over_limit = workbook([row1] * 1001)
        self.assertEqual(self.call("POST", preview_path, over_limit, cookie, csrf)[0], 422)


if __name__ == "__main__":
    unittest.main()
