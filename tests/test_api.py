"""Tests for the authenticated AshenAI backend API."""
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from bot.api import create_app


class FakeBot:
    def __init__(self, ready=True, closed=False):
        self.ready = ready
        self.closed = closed

    def is_ready(self):
        return self.ready

    def is_closed(self):
        return self.closed


class BackendApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bot = FakeBot()
        self.client = TestClient(TestServer(create_app(self.bot)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_homepage_serves_index_html_not_a_directory_listing(self):
        response = await self.client.get("/")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.headers.get("Content-Type", ""))
        body = await response.text()
        self.assertIn("<!doctype html", body.lower())
        self.assertNotIn("Index of /", body)

    async def test_dashboard_directory_serves_its_index_html(self):
        response = await self.client.get("/dashboard/")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.headers.get("Content-Type", ""))
        body = await response.text()
        self.assertIn("<!doctype html", body.lower())
        self.assertNotIn("Index of /dashboard", body)

    async def test_dashboard_without_trailing_slash_redirects_to_index(self):
        response = await self.client.get("/dashboard", allow_redirects=False)
        self.assertEqual(response.status, 308)
        self.assertEqual(response.headers.get("Location"), "/dashboard/")

    async def test_guides_directory_serves_its_index_html(self):
        response = await self.client.get("/guides/")
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.headers.get("Content-Type", ""))
        body = await response.text()
        self.assertIn("Provider guides", body)
        self.assertNotIn("Index of /guides", body)

    async def test_healthz_reports_readiness_without_provider_telemetry(self):
        response = await self.client.get("/healthz")
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["service"], "ashenai-api")
        self.assertEqual(payload["status"], "ok")
        self.assertTrue(payload["bot_ready"])
        self.assertTrue(payload["gateway_ready"])
        self.assertNotIn("gateway", payload)
        self.assertNotIn("providers", payload)
        self.assertNotIn("tracked_credentials", payload)
        self.assertNotIn("user_id", payload)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    async def test_readiness_reports_bot_state_without_provider_telemetry(self):
        response = await self.client.get("/readyz")
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["status"], "ready")
        self.assertTrue(payload["bot_ready"])
        self.assertTrue(payload["gateway_ready"])
        self.assertNotIn("gateway", payload)
        self.assertNotIn("providers", payload)
        self.assertNotIn("tracked_credentials", payload)

    async def test_live_command_catalog_returns_registered_commands_only(self):
        class FakeCommand:
            def __init__(self, name, description):
                self.name = name
                self.qualified_name = name
                self.description = description
                self.commands = []
                self.guild_only = False
                self.default_permissions = None
                self.checks = []

        class FakeTree:
            def get_commands(self):
                return [FakeCommand("chat", "Chat with AshenAI")]

        self.bot.tree = FakeTree()
        response = await self.client.get("/api/v1/commands")
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["source"], "registered_discord_commands")
        self.assertEqual(payload["counts"]["application"], 1)
        self.assertEqual(payload["commands"][0]["name"], "chat")
        self.assertEqual(payload["commands"][0]["category"], "ai")
        self.assertNotIn("apiKey", str(payload))

    async def test_public_provider_catalog_exposes_separate_service_catalogs(self):
        snapshot = {
            "schema_version": 1,
            "generated_at": "2026-12-19T00:00:00Z",
            "refresh_status": "available",
            "summary": {"provider_count": 1, "model_count": 1},
            "providers": {
                "groq": {
                    "name": "Groq", "adapter_id": "groq", "adapter_status": "native",
                    "model_count": 1, "models": [{"id": "llama-3.3"}],
                    "billing_classification": "unverified",
                }
            },
        }
        with patch("bot.api.provider_intelligence.snapshot", return_value=snapshot):
            response = await self.client.get("/api/v1/provider-catalog")
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["services"]["chat"]["providerCount"], 1)
        self.assertEqual(payload["services"]["image"]["connectableCount"], 4)
        self.assertEqual(payload["services"]["voice"]["connectableCount"], 1)
        self.assertTrue(payload["services"]["policy"]["greatSageVoiceLocked"])
        self.assertFalse(payload["services"]["policy"]["automaticFreeEnrollment"])
        self.assertNotIn("apiKey", str(payload))

    async def test_dashboard_media_provider_settings_require_login(self):
        response = await self.client.get("/api/v1/dashboard/media-providers")
        self.assertEqual(response.status, 401)

    async def test_dashboard_media_provider_mutations_require_login(self):
        response = await self.client.put("/api/v1/dashboard/media-providers/image", json={
            "provider": "cloudflare", "model": "@cf/black-forest-labs/flux-1-schnell",
            "accountId": "12345678", "apiKey": "not-a-real-key",
        })
        self.assertEqual(response.status, 401)

    async def test_dashboard_identity_requires_login(self):
        response = await self.client.get("/api/v1/me")
        self.assertEqual(response.status, 401)
        self.assertIn("Login required", await response.text())

    async def test_dashboard_overview_requires_login(self):
        response = await self.client.get("/api/v1/dashboard/overview")
        self.assertEqual(response.status, 401)

    async def test_ai_template_suggestions_require_login(self):
        response = await self.client.post("/api/v1/dashboard/templates/suggest", json={
            "provider": "openai", "model": "gpt-4o-mini",
            "instruction": "Improve this template", "template": {}
        })
        self.assertEqual(response.status, 401)

    async def test_playground_requires_login(self):
        response = await self.client.post("/api/v1/dashboard/playground", json={
            "provider": "openai", "model": "gpt-4o-mini", "message": "hello"
        })
        self.assertEqual(response.status, 401)

    async def test_provider_key_mutations_require_login(self):
        response = await self.client.post("/api/v1/dashboard/keys", json={
            "provider": "openai", "model": "gpt-4o-mini", "apiKey": "not-a-real-key"
        })
        self.assertEqual(response.status, 401)
        response = await self.client.delete("/api/v1/dashboard/keys/openai")
        self.assertEqual(response.status, 401)

    async def test_dashboard_keys_requires_login(self):
        response = await self.client.get("/api/v1/dashboard/keys")
        self.assertEqual(response.status, 401)

    async def test_dashboard_settings_requires_login(self):
        response = await self.client.get("/api/v1/dashboard/settings")
        self.assertEqual(response.status, 401)

    async def test_live_server_configuration_requires_login(self):
        response = await self.client.get("/api/v1/servers/123/settings")
        self.assertEqual(response.status, 401)
        response = await self.client.put("/api/v1/servers/123/settings", json={"lore": "test"})
        self.assertEqual(response.status, 401)

    async def test_server_settings_routes_require_login(self):
        response = await self.client.get("/api/v1/servers/123/settings")
        self.assertEqual(response.status, 401)
        response = await self.client.put("/api/v1/servers/123/settings", json={"lore": "test"})
        self.assertEqual(response.status, 401)

    async def test_server_template_install_routes_require_login(self):
        response = await self.client.get("/api/v1/servers/123/templates/installations")
        self.assertEqual(response.status, 401)
        response = await self.client.post("/api/v1/servers/123/templates/example/preview-ai")
        self.assertEqual(response.status, 401)
        response = await self.client.post("/api/v1/servers/123/templates/example/apply-ai", json={"confirm": True})
        self.assertEqual(response.status, 401)
        response = await self.client.post("/api/v1/servers/123/templates/rollback/example")
        self.assertEqual(response.status, 401)

    async def test_discord_template_import_requires_login(self):
        response = await self.client.post(
            "/api/v1/templates/import-discord", json={"url": "https://discord.new/example123"}
        )
        self.assertEqual(response.status, 401)

    async def test_template_version_routes_require_login(self):
        response = await self.client.get("/api/v1/templates/example/versions")
        self.assertEqual(response.status, 401)
        response = await self.client.post("/api/v1/templates/example/versions/1/restore")
        self.assertEqual(response.status, 401)

    async def test_template_publishing_routes_require_login(self):
        response = await self.client.post("/api/v1/templates/example/submit")
        self.assertEqual(response.status, 401)
        response = await self.client.get("/api/v1/owner/templates/submissions")
        self.assertEqual(response.status, 401)
        response = await self.client.post(
            "/api/v1/owner/templates/example/review", json={"action": "approve"}
        )
        self.assertEqual(response.status, 401)

    async def test_template_routes_require_login(self):
        response = await self.client.get("/api/v1/templates")
        guilds_response = await self.client.get("/api/v1/servers")
        self.assertEqual(guilds_response.status, 401)
        self.assertEqual(response.status, 401)
        response = await self.client.post("/api/v1/templates", json={})
        self.assertEqual(response.status, 401)

    async def test_api_info_describes_partial_oauth_boundary(self):
        response = await self.client.get("/api/v1")
        payload = await response.json()
        self.assertEqual(payload["status"], "dashboard_api_v1")
        self.assertEqual(payload["authentication"], "discord_oauth_pkce")
        self.assertEqual(payload["dashboard_data"], "discord_servers_personal_byok_playground_templates_server_settings")

    async def test_cors_does_not_reflect_untrusted_origins(self):
        response = await self.client.get(
            "/healthz", headers={"Origin": "https://attacker.invalid"}
        )
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    async def test_cors_allows_explicitly_configured_dashboard_origin_with_credentials(self):
        # The legacy Pages origin is not trusted by default in single-host mode.
        origin = "https://ashenai-website.pages.dev"
        self.client.server.app["allowed_origins"].add(origin)
        response = await self.client.get(
            "/healthz", headers={"Origin": origin}
        )
        self.assertEqual(
            response.headers["Access-Control-Allow-Origin"],
            origin,
        )
        self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")


if __name__ == "__main__":
    unittest.main()
