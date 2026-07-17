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

    def register(self):
        return self.client.post(
            "/register",
            data={"username": "player", "password": "secret1", "confirm": "secret1"},
        )

    def test_registration_logs_user_in(self):
        response = self.register()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/game")

        response = self.client.get("/profile")
        self.assertEqual(response.status_code, 200)

    def test_anonymous_user_can_claim_only_one_game(self):
        self.assertEqual(self.client.get("/game").status_code, 200)
        self.assertEqual(self.client.post("/api/game/start").status_code, 200)

        response = self.client.post("/api/game/start")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["auth_required"])
        self.assertEqual(self.client.get("/game").status_code, 302)

    def test_guest_score_is_saved_after_registration(self):
        self.client.post("/api/game/start")
        response = self.client.post(
            "/api/scores", json={"score": 1200, "lines": 7, "level": 1}
        )
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["auth_required"])

        self.register()
        response = self.client.get("/profile")
        self.assertIn(b"1200", response.data)

    def test_logged_in_user_can_save_score(self):
        self.register()
        response = self.client.post("/api/scores", json={"score": 1200, "lines": 7, "level": 1})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])

    def test_score_records_and_displays_ghost_mode(self):
        self.register()
        response = self.client.post(
            "/api/scores",
            json={"score": 900, "lines": 5, "level": 1, "ghost_enabled": True},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Ghost on", self.client.get("/profile").data)
        self.assertIn(b"Ghost on", self.client.get("/leaderboard").data)

    def test_score_rejects_non_boolean_ghost_mode(self):
        self.register()
        response = self.client.post(
            "/api/scores",
            json={"score": 100, "lines": 0, "level": 1, "ghost_enabled": "yes"},
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
