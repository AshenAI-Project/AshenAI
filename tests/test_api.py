"""Tests for the minimal public AshenAI backend API."""
import unittest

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
        self.client = TestClient(TestServer(create_app(FakeBot())))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_healthz_reports_service_without_private_data(self):
        response = await self.client.get("/healthz")
        self.assertEqual(response.status, 200)
        payload = await response.json()
        self.assertEqual(payload["service"], "ashenai-api")
        self.assertEqual(payload["status"], "ok")
        self.assertNotIn("user_id", payload)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    async def test_readiness_reports_bot_state(self):
        response = await self.client.get("/readyz")
        self.assertEqual(response.status, 200)
        self.assertEqual((await response.json())["status"], "ready")

    async def test_dashboard_data_is_not_exposed_without_authentication(self):
        response = await self.client.get("/api/v1/me")
        self.assertEqual(response.status, 503)
        self.assertEqual((await response.json())["error"], "dashboard_api_unavailable")

    async def test_api_info_is_explicit_about_authentication_boundary(self):
        response = await self.client.get("/api/v1")
        payload = await response.json()
        self.assertEqual(payload["status"], "readiness_only")
        self.assertEqual(payload["authentication"], "discord_oauth_not_configured")

    async def test_cors_does_not_reflect_untrusted_origins(self):
        response = await self.client.get(
            "/healthz", headers={"Origin": "https://attacker.invalid"}
        )
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)


if __name__ == "__main__":
    unittest.main()
