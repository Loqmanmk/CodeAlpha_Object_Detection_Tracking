import asyncio

import pytest
from pydantic import ValidationError

from tracker.core.domain import LineCrossed, ZoneExited
from tracker.web.cache import InMemoryCache, create_cache
from tracker.web.errors import ApiError
from tracker.web.schemas import SessionCreate, counts_from_stats, live_event, zones_from_stats
from tracker.web.settings import WebSettings
from tracker.web.uploads import _signature_matches
from tracker.web.url_guard import check_stream_url


class TestSettings:
    def test_defaults_are_valid(self) -> None:
        assert WebSettings().max_sessions_per_client == 2

    @pytest.mark.parametrize(
        "origin", ["*", "localhost:5173", "ftp://x.example", "https://x.example/path"]
    )
    def test_cors_origins_must_be_explicit(self, origin: str) -> None:
        with pytest.raises(ValidationError, match="origin"):
            WebSettings(cors_origins=[origin])

    def test_trailing_slash_is_normalised(self) -> None:
        assert WebSettings(cors_origins=["https://a.example/"]).cors_origins == [
            "https://a.example"
        ]

    def test_rate_limit_format(self) -> None:
        with pytest.raises(ValidationError):
            WebSettings(rate_limit_sessions="lots")


class TestCache:
    def test_set_get_delete(self) -> None:
        async def scenario() -> None:
            cache = InMemoryCache()
            await cache.set("k", "v", ttl_seconds=60)
            assert await cache.get("k") == "v"
            assert await cache.delete("k")
            assert await cache.get("k") is None
            assert not await cache.delete("k")

        asyncio.run(scenario())

    def test_entries_expire(self) -> None:
        now = [0.0]

        async def scenario() -> None:
            cache = InMemoryCache(clock=lambda: now[0])
            await cache.set("k", "v", ttl_seconds=10)
            now[0] = 11
            assert await cache.get("k") is None

        asyncio.run(scenario())

    def test_factory(self) -> None:
        assert isinstance(create_cache("memory://"), InMemoryCache)


class TestStreamUrlGuard:
    @pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://8.8.8.8/x", "rtsp://"])
    def test_scheme_allow_list(self, url: str) -> None:
        with pytest.raises(ApiError) as exc:
            asyncio.run(check_stream_url(url, allow_private=False))
        assert exc.value.code == "invalid_stream_url"

    @pytest.mark.parametrize(
        "url",
        [
            "rtsp://127.0.0.1/live",
            "http://10.0.0.5:8080/video",
            "http://169.254.169.254/latest/meta-data",
            "rtsp://[::1]/live",
            "http://localhost/stream",
        ],
    )
    def test_private_addresses_are_blocked(self, url: str) -> None:
        with pytest.raises(ApiError) as exc:
            asyncio.run(check_stream_url(url, allow_private=False))
        assert exc.value.code == "stream_not_allowed"

    def test_public_ip_is_allowed(self) -> None:
        asyncio.run(check_stream_url("rtsp://8.8.8.8/live", allow_private=False))

    def test_private_allowed_when_configured(self) -> None:
        asyncio.run(check_stream_url("rtsp://192.168.1.20/live", allow_private=True))


class TestSchemas:
    def test_counts_from_flat_stats(self) -> None:
        counts = counts_from_stats(
            {
                "line_counter.in": 3,
                "line_counter.out": 1,
                "line_counter.in.car": 2,
                "line_counter.in.person": 1,
                "line_counter.out.traffic light": 1,
                "other.x": 9,
            }
        )

        assert counts.in_total == 3
        assert counts.out_total == 1
        assert counts.in_by_class == {"car": 2, "person": 1}
        assert counts.out_by_class == {"traffic light": 1}

    def test_live_event_shapes(self) -> None:
        crossed = live_event(LineCrossed(1, "car", "in", 2.5, "gate"))
        exited = live_event(ZoneExited(2, "person", "door", 9.0, dwell_seconds=4.0))

        assert crossed.model_dump(exclude_none=True) == {
            "type": "event",
            "event": "line_crossed",
            "track_id": 1,
            "class_name": "car",
            "timestamp": 2.5,
            "direction": "in",
            "line_id": "gate",
        }
        assert exited.dwell_seconds == 4.0

    @pytest.mark.parametrize(
        "body",
        [
            {"source": {"kind": "webcam"}},
            {"source": {"kind": "upload", "upload_id": "../../etc/passwd"}},
            {"source": {"kind": "demo"}, "confidence": 2},
            {"source": {"kind": "demo"}, "classes": ["dragon"]},
            {"source": {"kind": "demo"}, "tracker": "magic"},
            {"source": {"kind": "demo"}, "extra": True},
        ],
    )
    def test_session_create_rejects_bad_input(self, body: dict[str, object]) -> None:
        with pytest.raises(ValidationError):
            SessionCreate.model_validate(body)


@pytest.mark.parametrize(
    ("extension", "head", "expected"),
    [
        (".mp4", b"\x00\x00\x00\x18ftypmp42", True),
        (".mp4", b"<html><body>hi", False),
        (".webm", b"\x1a\x45\xdf\xa3rest", True),
        (".avi", b"RIFF\x00\x00\x00\x00AVI LIST", True),
        (".avi", b"RIFF\x00\x00\x00\x00WAVEfmt ", False),
    ],
)
def test_file_signatures(extension: str, head: bytes, expected: bool) -> None:
    assert _signature_matches(extension, head) is expected


def test_zones_from_flat_stats() -> None:
    zones = zones_from_stats(
        {
            "zone_dwell.parking.inside": 2,
            "zone_dwell.parking.visits": 5,
            "zone_dwell.parking.avg_dwell_s": 4.25,
            "zone_dwell.parking.max_dwell_s": 12.0,
            "zone_dwell.dock-1.visits": 1,
            "line_counter.in": 3,
        }
    )

    by_id = {zone.zone_id: zone for zone in zones}
    assert set(by_id) == {"parking", "dock-1"}
    assert by_id["parking"].inside == 2
    assert by_id["parking"].avg_dwell_s == 4.25
    assert by_id["dock-1"].visits == 1
    assert by_id["dock-1"].max_dwell_s == 0.0


def test_session_create_accepts_every_tracker() -> None:
    for name in ("deepsort", "sort", "bytetrack"):
        assert SessionCreate.model_validate({"source": {"kind": "demo"}, "tracker": name})
