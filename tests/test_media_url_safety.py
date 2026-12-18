import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.media import (
    MediaError,
    _fetch_remote_image,
    _parse_safe_https_url,
    _validate_public_https_url,
)


PNG = b"\x89PNG\r\n\x1a\n" + b"image-payload"


class SafeImageUrlTests(unittest.TestCase):
    def test_rejects_http_userinfo_and_nonstandard_ports(self):
        for url in (
            "http://cdn.bigmodel.cn/image.png",
            "https://user@cdn.bigmodel.cn/image.png",
            "https://cdn.bigmodel.cn:8443/image.png",
        ):
            with self.subTest(url=url), self.assertRaises(MediaError):
                _parse_safe_https_url(url)

    def test_rejects_private_ip_literals(self):
        for url in (
            "https://127.0.0.1/image.png",
            "https://10.0.0.1/image.png",
            "https://169.254.169.254/latest/meta-data",
            "https://[::1]/image.png",
        ):
            with self.subTest(url=url), self.assertRaises(MediaError):
                _parse_safe_https_url(url)

    def test_vendor_domain_check_uses_a_dns_boundary(self):
        parsed, hostname, port, literal = _parse_safe_https_url(
            "https://cdn.bigmodel.cn/image.png", allowed_domains=("bigmodel.cn",)
        )
        self.assertEqual(hostname, "cdn.bigmodel.cn")
        self.assertEqual(port, 443)
        self.assertIsNone(literal)
        self.assertEqual(parsed.scheme, "https")
        for url in (
            "https://evilbigmodel.cn/image.png",
            "https://bigmodel.cn.attacker.example/image.png",
        ):
            with self.subTest(url=url), self.assertRaises(MediaError):
                _parse_safe_https_url(url, allowed_domains=("bigmodel.cn",))

    def test_rejects_malformed_and_oversized_urls(self):
        with self.assertRaises(MediaError):
            _parse_safe_https_url("not a URL")
        with self.assertRaises(MediaError):
            _parse_safe_https_url("https://cdn.bigmodel.cn/" + "a" * 5000)


class SafeImageUrlAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_dns_that_resolves_to_private_address(self):
        async def fake_getaddrinfo(*args, **kwargs):
            return [
                (2, 1, 6, "", ("8.8.8.8", 443)),
                (2, 1, 6, "", ("127.0.0.1", 443)),
            ]

        async def fake_wait_for(awaitable, timeout):
            return await awaitable

        fake_loop = SimpleNamespace(getaddrinfo=fake_getaddrinfo)
        with patch("core.media.asyncio.get_running_loop", return_value=fake_loop), patch(
            "core.media.asyncio.wait_for", new=fake_wait_for
        ):
            with self.assertRaises(MediaError):
                await _validate_public_https_url("https://images.example/image.png")

    async def test_accepts_public_dns_destination(self):
        async def fake_getaddrinfo(*args, **kwargs):
            return [(2, 1, 6, "", ("1.1.1.1", 443))]

        async def fake_wait_for(awaitable, timeout):
            return await awaitable

        fake_loop = SimpleNamespace(getaddrinfo=fake_getaddrinfo)
        with patch("core.media.asyncio.get_running_loop", return_value=fake_loop), patch(
            "core.media.asyncio.wait_for", new=fake_wait_for
        ):
            parsed = await _validate_public_https_url("https://images.example/image.png")
        self.assertEqual(parsed.hostname, "images.example")

    async def test_redirects_are_revalidated_and_never_followed_automatically(self):
        class FakeResponse:
            def __init__(self, status, headers=None, body=b""):
                self.status = status
                self.headers = headers or {}
                self.content_length = len(body)
                self.content = None
                self.body = body

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def read(self):
                return self.body

        class FakeSession:
            def __init__(self):
                self.calls = []
                self.responses = [
                    FakeResponse(302, {"Location": "/final.png"}),
                    FakeResponse(200, body=PNG),
                ]

            def get(self, url, **kwargs):
                self.calls.append((url, kwargs))
                return self.responses.pop(0)

        session = FakeSession()
        with patch("core.media._validate_public_https_url", new=AsyncMock()) as validate:
            result = await _fetch_remote_image(
                session, "https://cdn.bigmodel.cn/start", timeout=45,
                allowed_domains=("bigmodel.cn",),
            )

        self.assertEqual(result, PNG)
        self.assertEqual(len(session.calls), 2)
        self.assertTrue(all(call[1]["allow_redirects"] is False for call in session.calls))
        self.assertEqual(validate.await_args_list[0].args[1], ("bigmodel.cn",))
        self.assertIsNone(validate.await_args_list[1].args[1])

    async def test_private_redirect_target_is_rejected_before_fetch(self):
        class FakeResponse:
            status = 302
            headers = {"Location": "https://127.0.0.1/secret"}
            content_length = 0
            content = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

        class FakeSession:
            def __init__(self):
                self.calls = []

            def get(self, url, **kwargs):
                self.calls.append(url)
                return FakeResponse()

        session = FakeSession()

        async def validate(url, allowed_domains=None):
            if "127.0.0.1" in url:
                raise MediaError("The provider returned an unsafe image URL.")

        with patch("core.media._validate_public_https_url", side_effect=validate):
            with self.assertRaises(MediaError):
                await _fetch_remote_image(session, "https://cdn.bigmodel.cn/start", timeout=45)

        self.assertEqual(session.calls, ["https://cdn.bigmodel.cn/start"])


if __name__ == "__main__":
    unittest.main()
