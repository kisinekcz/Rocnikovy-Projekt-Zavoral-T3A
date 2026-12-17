import unittest

from app.main import (
    build_recent_window_summary,
    build_topic_insights,
    build_topic_shift_summary,
    filter_posts_for_dashboard,
    infer_topic_from_text,
    infer_topics_from_text,
    normalize_instagram_records,
    summarize_instagram_payload,
    validate_supported_instagram_payload,
)


class InstagramImportValidationTests(unittest.TestCase):
    def test_posts_array_is_recognized(self):
        payload = {
            "posts": [
                {"caption": "A short astronomy post", "media_type": "IMAGE"},
                {"caption": "Another post about study habits", "media_type": "VIDEO"},
            ]
        }

        result = summarize_instagram_payload(payload)

        self.assertTrue(result["is_likely_instagram_export"])
        self.assertEqual(result["record_count"], 2)
        self.assertIn("astronomy", result["preview"][0].lower())

    def test_profile_only_payload_is_rejected(self):
        payload = {
            "profile": {
                "username": "demo_user",
                "name": "Demo User",
            }
        }

        result = summarize_instagram_payload(payload)

        self.assertFalse(result["is_likely_instagram_export"])
        self.assertEqual(result["record_count"], 0)

    def test_normalize_instagram_records_extracts_minimal_fields(self):
        payload = {
            "posts": [
                {
                    "media_type": "IMAGE",
                    "creation_timestamp": 1710000000,
                    "caption": "A concise post about astronomy and science",
                    "id": "abc123",
                },
                {
                    "media_type": "VIDEO",
                    "timestamp": "2026-11-02T15:00:00Z",
                    "text": "Study habits improve focus",
                    "shortcode": "xyz456",
                },
            ]
        }

        result = normalize_instagram_records(payload)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["media_type"], "image")
        self.assertIn("astronomy", result[0]["text"].lower())
        self.assertEqual(result[1]["source"], "instagram_json")
        self.assertIn("timestamp", result[1])

    def test_mobile_scan_import_keeps_caption_time_and_media_only(self):
        payload = [
            {
                "reel_key": "creator|#desafio",
                "timestamp": "2026-11-18T11:16:40Z",
                "watch_duration_sec": 2,
                "author": "creator",
                "caption": "#desafio",
                "audio": "track name",
                "hashtags": ["#desafio", "#challenge"],
                "mentions": ["@someone"],
                "other_texts": [
                    "Profilový obrázek creator",
                    "creator říká: „são poucos que tem esse dom, viu? #desafio #challenge“",
                    "another.user říká: „unrelated comment text“",
                    "24. října",
                    "Profilový obrázek nextcreator",
                    "Description from the next video",
                    "Repostováno 85142x",
                ],
            },
            {
                "reel_key": "creator|1/3",
                "timestamp": "2026-11-18T11:16:45Z",
                "watch_duration_sec": 2,
                "author": "creator",
                "caption": "1/3",
                "audio": "track name",
                "hashtags": [],
                "mentions": [],
                "other_texts": [],
            },
            {
                "reel_key": "creator|A real caption",
                "timestamp": "2026-11-18T11:17:10Z",
                "watch_duration_sec": 25,
                "author": "creator",
                "caption": "A real caption about relationships #viral",
                "audio": "track name",
                "hashtags": ["#explore"],
                "mentions": [],
                "other_texts": ["comment text", "Reposted 100 times"],
            },
            {
                "reel_key": "creator|empty",
                "timestamp": "2026-11-18T11:17:28Z",
                "watch_duration_sec": 0,
                "author": "creator",
                "caption": "",
                "audio": "",
                "hashtags": [],
                "mentions": [],
                "other_texts": [],
            },
        ]

        result = normalize_instagram_records(payload)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["text"], "são poucos que tem esse dom, viu?")
        self.assertEqual(result[0]["media_type"], "video")
        self.assertIsNotNone(result[0]["created_at"])
        self.assertIsNone(result[0]["external_id"])
        self.assertNotIn("unrelated comment", result[0]["text"])
        self.assertNotIn("Profilový obrázek", result[0]["text"])
        self.assertNotIn("next video", result[0]["text"])
        self.assertNotIn("října", result[0]["text"])
        self.assertIn("topic_text", result[0])
        self.assertEqual(infer_topic_from_text(result[0]["topic_text"]), "Humor")
        self.assertEqual(result[1]["text"], "A real caption about relationships")

        validation = validate_supported_instagram_payload(payload)
        self.assertTrue(validation["ok"])
        self.assertEqual(validation["record_count"], 2)

    def test_mobile_scan_topic_inference_uses_description_and_hashtags(self):
        payload = [{
            "reel_key": "jonandgramps|Brýle Oakley Meta",
            "timestamp": "2026-11-18T11:17:10Z",
            "author": "jonandgramps",
            "caption": "Brýle Oakley Meta",
            "hashtags": ["#grandpa", "#prank"],
            "other_texts": [
                "Profilový obrázek jonandgramps",
                "Sledovat Jonandgramps",
                "Boom 😂😂😂 #grandpa #explore #prank …",
                "Repostováno 3207x",
            ],
        }]

        record = normalize_instagram_records(payload)[0]
        topics = infer_topics_from_text(record["topic_text"])

        self.assertIn("Brýle Oakley Meta", record["text"])
        self.assertNotIn("Boom", record["text"])
        self.assertNotIn("#prank", record["text"])
        self.assertIn("Technology", topics)
        self.assertIn("Humor", topics)

    def test_mobile_scan_preview_returns_only_caption_and_topics(self):
        payload = [{
            "reel_key": "44acestech|#memes",
            "timestamp": "2026-11-18T11:24:03Z",
            "author": "44acestech",
            "caption": "#memes",
            "hashtags": ["#memes", "#tech", "#minecraft", "#gaming", "#calculator"],
            "other_texts": [
                "Profilový obrázek 44acestech",
                "44acestech říká: „Holy peak (CE ScreenCopy) #memes #tech #minecraft #gaming #calculator“",
                "Přejít na profil aivrac",
                "aivrac říká: „getting more frames than my pc“",
                "Zobrazit 13 dalších odpovědí",
            ],
        }]

        validation = validate_supported_instagram_payload(payload)

        self.assertTrue(validation["ok"])
        self.assertEqual(validation["preview"], [{
            "caption": "Holy peak (CE ScreenCopy)",
            "topics": ["Gaming", "Technology", "Humor"],
        }])

    def test_mobile_scan_recovers_caption_after_ui_vote_label(self):
        payload = [{
            "reel_key": "aarav_kapadiya|Hlasovat",
            "author": "aarav_kapadiya",
            "caption": "Hlasovat",
            "other_texts": [
                "Hlasovat",
                "•",
                "25,7 tis. reakcí",
                "Profilový obrázek aarav_kapadiya",
                "aarav_kapadiya",
                "Sledovat Aarav Kapadiya",
                "who needs the racing line …",
                "Přejít na profil another_user",
                "another_user říká: „unrelated comment“",
            ],
        }]

        records = normalize_instagram_records(payload)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["text"], "who needs the racing line")

    def test_mobile_scan_skips_truncated_connector_fragment(self):
        payload = [{
            "reel_key": "biiccy|1/2",
            "author": "biiccy",
            "caption": "1/2",
            "other_texts": [
                "Profilový obrázek biiccy",
                "biiccy říká: „and ever …“",
            ],
        }]

        self.assertEqual(normalize_instagram_records(payload), [])

    def test_mobile_scan_deduplicates_repeated_video_snapshots(self):
        payload = [
            {
                "reel_key": "creator|first capture",
                "timestamp": "2026-11-18T11:16:40Z",
                "author": "creator",
                "caption": "A repeated video caption",
            },
            {
                "reel_key": "creator|later capture",
                "timestamp": "2026-11-18T11:16:45Z",
                "author": "creator",
                "caption": "A repeated video caption",
            },
        ]

        result = normalize_instagram_records(payload)

        self.assertEqual(len(result), 1)

    def test_infer_topic_from_text_uses_keyword_rules(self):
        self.assertEqual(infer_topic_from_text("astronomy and the universe"), "Science")
        self.assertEqual(infer_topic_from_text("friends and communication"), "Relationships")
        self.assertEqual(infer_topic_from_text("automating python scripts"), "Technology")
        self.assertEqual(infer_topic_from_text("burnout and anxiety after a long workday"), "Psychology")

    def test_inference_does_not_match_keywords_inside_unrelated_words(self):
        topics = infer_topics_from_text("Send this to your love #kawaii")

        self.assertIn("Relationships", topics)
        self.assertNotIn("Technology", topics)

    def test_unmatched_text_is_not_automatically_classified_as_lifestyle(self):
        self.assertEqual(infer_topics_from_text("unusual words without a topic signal"), [])
        self.assertEqual(infer_topic_from_text("unusual words without a topic signal"), "Neurčeno")

    def test_infer_topics_from_text_returns_multiple_matches(self):
        topics = infer_topics_from_text("friends and python automation with astronomy")

        self.assertIn("Relationships", topics)
        self.assertIn("Technology", topics)
        self.assertIn("Science", topics)
        self.assertLessEqual(len(topics), 3)

    def test_infer_topic_from_text_prioritizes_psychology_for_exhaustion_language(self):
        self.assertEqual(infer_topic_from_text("feeling overwhelmed and exhausted after a long workday"), "Psychology")

    def test_filter_posts_for_dashboard_applies_topic_and_media_filters(self):
        posts = [
            {"text": "Astronomy and the universe", "media_type": "video", "categories": ["Science"]},
            {"text": "Friends and communication", "media_type": "image", "categories": ["Relationships"]},
            {"text": "Python automation", "media_type": "carousel", "categories": ["Technology"]},
        ]

        result = filter_posts_for_dashboard(posts, topic="Science", media_type="video")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["categories"][0], "Science")

    def test_filter_posts_for_dashboard_matches_inferred_topic_when_category_is_missing(self):
        posts = [
            {"text": "A funny sketch about school life", "media_type": "video", "categories": []},
            {"text": "Python automation tips", "media_type": "image", "categories": ["Technology"]},
        ]

        result = filter_posts_for_dashboard(posts, topic="Humor", media_type="video")

        self.assertEqual(len(result), 1)
        self.assertIn("funny", result[0]["text"].lower())

    def test_nested_edges_payload_is_normalized(self):
        payload = {
            "data": {
                "user": {
                    "edge_owner_to_timeline_media": {
                        "edges": [
                            {
                                "node": {
                                    "media_type": "IMAGE",
                                    "taken_at_timestamp": 1710000000,
                                    "edge_media_to_caption": {
                                        "edges": [{"node": {"text": "A short post about astronomy and science"}}]
                                    },
                                }
                            }
                        ]
                    }
                }
            }
        }

        result = normalize_instagram_records(payload)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["media_type"], "image")
        self.assertIn("astronomy", result[0]["text"].lower())
        self.assertIsNotNone(result[0]["created_at"])

    def test_taken_at_timestamp_is_used_for_created_at(self):
        payload = {
            "posts": [{
                "id": "post-1",
                "media_type": "VIDEO",
                "taken_at_timestamp": 1710000000,
                "caption": "Communication and friendships are important",
            }]
        }

        result = normalize_instagram_records(payload)

        self.assertEqual(len(result), 1)
        self.assertIsNotNone(result[0]["created_at"])

    def test_supported_payload_validation_accepts_supported_instagram_format(self):
        payload = {
            "data": {
                "user": {
                    "edge_owner_to_timeline_media": {
                        "edges": [
                            {
                                "node": {
                                    "media_type": "VIDEO",
                                    "taken_at_timestamp": 1710000000,
                                    "edge_media_to_caption": {
                                        "edges": [{"node": {"text": "A post about communication and friendships"}}]
                                    },
                                }
                            }
                        ]
                    }
                }
            }
        }

        validation = validate_supported_instagram_payload(payload)

        self.assertTrue(validation["ok"])
        self.assertEqual(validation["record_count"], 1)

    def test_build_topic_insights_creates_summaries_for_recent_and_overall_data(self):
        insights = build_topic_insights(
            [("Science", 6), ("Technology", 4)],
            [("Science", 3), ("Technology", 2)]
        )

        self.assertTrue(any(item["title"] == "Nejčastější téma" for item in insights))
        self.assertTrue(any(item["title"] == "Celkový profil" for item in insights))

    def test_build_topic_insights_adds_reflection_summary_when_recent_data_exist(self):
        insights = build_topic_insights(
            [("Science", 6), ("Technology", 4)],
            [("Science", 3), ("Technology", 2)]
        )

        self.assertTrue(any(item["title"] == "Reflexní vývoj" for item in insights))
        self.assertTrue(any("30 dní" in item["text"] for item in insights))

    def test_build_recent_window_summary_provides_a_reflection_snapshot(self):
        summary = build_recent_window_summary(
            [("Science", 6), ("Technology", 4)],
            [("Relationships", 9), ("Science", 6), ("Technology", 4)]
        )

        self.assertEqual(summary["window_days"], 30)
        self.assertEqual(summary["dominant_topic"], "Science")
        self.assertEqual(summary["recent_total"], 10)
        self.assertIn("Relationships", summary["overall_top_topic"])

    def test_build_topic_shift_summary_identifies_topic_growth(self):
        summary = build_topic_shift_summary(
            [("Science", 12), ("Relationships", 8), ("Technology", 4)],
            [("Science", 9), ("Relationships", 2), ("Technology", 5)]
        )

        self.assertTrue(summary[0][0] == "Science")
        self.assertTrue(summary[0][1] > 0)
        self.assertTrue(any(item[0] == "Relationships" for item in summary))

    def test_build_topic_insights_adds_reflection_note(self):
        insights = build_topic_insights(
            [("Science", 6), ("Technology", 4)],
            [("Science", 3), ("Technology", 2)]
        )

        self.assertTrue(any("note" in item for item in insights))
        self.assertTrue(any("posledních 30 dnech" in item.get("note", "") for item in insights))

    def test_supported_payload_validation_rejects_profile_only_payload(self):
        payload = {"profile": {"username": "demo_user"}}

        validation = validate_supported_instagram_payload(payload)

        self.assertFalse(validation["ok"])
        self.assertIn("neodpovídá", validation["reason"].lower())


if __name__ == "__main__":
    unittest.main()
