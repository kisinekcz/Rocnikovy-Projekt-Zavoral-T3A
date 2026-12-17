import os
import tempfile
import unittest

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["MINDSCOPE_DATABASE_URL"] = f"sqlite:///{_tmp.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.analytics import build_attention_analytics  # noqa: E402
from app.importer import normalize_instagram_records  # noqa: E402
from app.main import app  # noqa: E402


def rec(i, caption, secs, tags=(), author="a", has_description=True, visits=1):
    return {"id": i, "session": f"s-{i}", "timestamp": f"2026-12-15T10:0{i}:00+01:00", "reel_key": f"{author}|{i}",
            "watch_duration_sec": secs, "visits": visits, "has_description": has_description, "author": author,
            "caption": caption, "audio": "", "hashtags": [f"#{t}" for t in tags],
            "other_texts": ["someone říká: „NOT MINE“"]}


class AppV2Tests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.delete("/api/imports?user_id=1")

    def upload(self, payload):
        import json
        return self.client.post("/api/import/instagram", data={"consent": "true"},
                                files={"file": ("e.json", json.dumps(payload), "application/json")})

    def test_v2_fields_and_no_description_kept_blank(self):
        records = normalize_instagram_records([rec(1, "Funny cat #cats", 12, ["cats"]),
                                               rec(2, "Zobrazit víc", 3, has_description=False)])
        self.assertEqual(records[0]["watch_seconds"], 12)
        self.assertEqual(records[0]["text"], "Funny cat")
        self.assertEqual(records[0]["hashtags"], ["cats"])
        self.assertEqual(records[1]["text"], "")
        self.assertNotIn("NOT MINE", str(records))

    def test_reimport_merges_without_duplicates(self):
        payload = [rec(1, "Minecraft speedrun", 20, ["gaming"]), rec(2, "Cooking pasta recipe", 5)]
        self.assertEqual(self.upload(payload).json()["created"], 2)
        again = self.upload(payload + [rec(3, "Cat video", 8)]).json()
        self.assertEqual((again["created"], again["updated"]), (1, 2))
        self.assertEqual(len(self.client.get("/api/posts").json()), 3)

    def test_manual_category_survives_reimport(self):
        from app import models
        from app.database import SessionLocal
        payload = [rec(1, "Minecraft speedrun", 20)]
        self.upload(payload)
        db = SessionLocal()
        try:
            pc = db.query(models.PostCategory).first()
            pc.origin = "manual"
            db.commit()
            name = db.query(models.Category).get(pc.category_id).name
        finally:
            db.close()
        self.upload(payload)
        self.assertEqual(self.client.get("/api/posts").json()[0]["categories"], [name])

    def test_analytics(self):
        self.upload([rec(1, "Minecraft speedrun", 30, ["gaming"], author="x"), rec(2, "Funny meme", 2, author="y")])
        data = self.client.get("/api/analytics").json()
        self.assertEqual(data["total_reels"], 2)
        self.assertEqual(data["total_seconds"], 32)
        self.assertEqual(data["skim_count"], 1)
        self.assertEqual(data["engaged_count"], 1)
        self.assertEqual(data["creators"][0]["author"], "x")

    def test_analytics_without_attention_data(self):
        self.assertFalse(build_attention_analytics([{"text": "demo", "categories": []}])["available"])

    def test_topic_filter_and_unassigned(self):
        self.upload([rec(1, "Minecraft speedrun", 30), rec(2, "zzz qqq", 5)])
        self.assertEqual(len(self.client.get("/api/posts?topic=Gaming").json()), 1)
        self.assertEqual(len(self.client.get("/api/posts?topic=Neurčeno").json()), 1)


if __name__ == "__main__":
    unittest.main()
