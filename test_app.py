import os
import tempfile
import unittest

from app import create_app


class TetrisAppTest(unittest.TestCase):
    def setUp(self):
        fd, self.database_path = tempfile.mkstemp()
        os.close(fd)
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": self.database_path})
        self.client = self.app.test_client()

    def tearDown(self):
        os.unlink(self.database_path)

    def register_and_login(self):
        self.client.post("/register", data={"username": "player", "password": "secret1", "confirm": "secret1"})
        return self.client.post("/login", data={"username": "player", "password": "secret1"})

    def test_registration_and_login(self):
        response = self.register_and_login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/game")

    def test_anonymous_score_is_rejected(self):
        response = self.client.post("/api/scores", json={"score": 10, "lines": 1, "level": 1})
        self.assertEqual(response.status_code, 302)

    def test_logged_in_user_can_save_score(self):
        self.register_and_login()
        response = self.client.post("/api/scores", json={"score": 1200, "lines": 7, "level": 1})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()

