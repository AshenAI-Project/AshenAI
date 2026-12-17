"""Regression tests for Bifrost governance errors versus upstream provider auth errors."""

import unittest

from core.gateway import _bifrost_error_type, _explain, _is_bifrost_error


class BifrostErrorClassificationTests(unittest.TestCase):
    def test_nested_provider_blocked_is_bifrost_error(self):
        body = '{"error":{"type":"provider_blocked","message":"provider not allowed"}}'
        self.assertEqual(_bifrost_error_type(body), "provider_blocked")
        self.assertTrue(_is_bifrost_error(body))
        self.assertIn("virtual key", _explain(403, "openrouter", body).lower())
        self.assertIn("may be valid", _explain(403, "openrouter", body).lower())

    def test_top_level_invalid_virtual_key_is_bifrost_error(self):
        body = '{"type":"invalid_virtual_key","message":"invalid key"}'
        self.assertEqual(_bifrost_error_type(body), "invalid_virtual_key")
        self.assertTrue(_is_bifrost_error(body))
        self.assertIn("runtime virtual key", _explain(401, "openrouter", body).lower())

    def test_actual_model_blocked_response_with_false_marker_is_bifrost_error(self):
        # Matches the shape returned by the live Bifrost gateway in production.
        body = (
            '{"type":"model_blocked","is_bifrost_error":false,"status_code":403,'
            '"error":{"message":"Model \'openrouter/free\' is not allowed for '
            'virtual key \'ashenai-runtime\'"},'
            '"extra_fields":{"provider":"openrouter","original_model_requested":"openrouter/free"}}'
        )
        truncated_body = body[:300]
        self.assertEqual(_bifrost_error_type(truncated_body), "model_blocked")
        self.assertTrue(_is_bifrost_error(truncated_body))
        message = _explain(403, "openrouter", truncated_body)
        self.assertIn("Bifrost gateway denied access", message)
        self.assertIn("Your provider key may be valid", message)
        self.assertNotIn("OpenRouter rejected", message)

    def test_real_openrouter_403_keeps_oauth_guidance(self):
        body = '{"error":{"message":"invalid token","code":401}}'
        self.assertFalse(_is_bifrost_error(body))
        self.assertIn("OpenRouter rejected", _explain(403, "openrouter", body))

    def test_unknown_json_is_not_misclassified(self):
        body = '{"type":"some_other_error"}'
        self.assertFalse(_is_bifrost_error(body))
        self.assertIsNone(_bifrost_error_type(body))


if __name__ == "__main__":
    unittest.main()
