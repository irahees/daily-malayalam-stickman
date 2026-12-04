import unittest
from unittest.mock import patch

from src.elevenlabs_tts import QuotaExceeded, remaining_characters, generate_speech


class ElevenLabsTtsTests(unittest.TestCase):
    def test_remaining_characters(self):
        self.assertEqual(remaining_characters({"character_count": 25, "character_limit": 100}), 75)

    def test_remaining_never_negative(self):
        self.assertEqual(remaining_characters({"character_count": 120, "character_limit": 100}), 0)

    def test_missing_usage_is_unknown(self):
        self.assertIsNone(remaining_characters({"tier": "free"}))

    @patch("src.elevenlabs_tts.get_subscription")
    def test_quota_guard_stops_before_generation(self, subscription):
        subscription.return_value = {
            "character_count": 99, "character_limit": 100,
            "max_credit_limit_extension": 0,
        }
        with patch("src.elevenlabs_tts._request") as request:
            with self.assertRaises(QuotaExceeded):
                generate_speech("two chars", "voice-id", "out.mp3", api_key="test")
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
