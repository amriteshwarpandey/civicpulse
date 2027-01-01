import io
import math
import random
from datetime import UTC, datetime, timedelta

import pytest
from PIL import Image

from app.core.errors import NotFound, Unprocessable
from app.geo import cells_around, clusters, distance_m
from app.matching import match_score
from app.priority import score, time_to_fix
from app.seed import draw
from app.storage import LocalStore, S3Store
from app.tasks import decide
from app.vision.analyser import BasicAnalyser, similarity
from app.vision.images import clean_photo

NOW = datetime(2026, 6, 1, tzinfo=UTC)


def test_distance_against_a_known_value():
    assert distance_m(18.5204, 73.8567, 19.0760, 72.8777) == pytest.approx(
        120_150, rel=0.01
    )  # Pune to Mumbai
    assert distance_m(1, 1, 1, 1) == 0


def test_close_points_always_share_a_lock_cell():
    """Includes points on both sides of whole degrees, the equator and the prime meridian."""
    rng = random.Random(1)
    for _ in range(4000):
        lat = rng.choice([rng.uniform(-69, 69), rng.randint(-60, 60) + rng.uniform(-1e-4, 1e-4)])
        lon = rng.choice([rng.uniform(-179, 179), rng.uniform(-1e-4, 1e-4)])
        angle, metres = rng.uniform(0, 6.283), rng.uniform(0, 59)
        lat2 = lat + metres * math.cos(angle) / 111_320
        lon2 = lon + metres * math.sin(angle) / (111_320 * math.cos(math.radians(lat)))
        assert set(cells_around(lat, lon)) & set(cells_around(lat2, lon2))


def test_lock_cells_are_sorted_and_far_points_do_not_block_each_other():
    here, there = cells_around(18.52, 73.85), cells_around(18.53, 73.86)
    assert here == sorted(here) and len(set(here)) == 9
    assert not set(here) & set(there)


def test_clusters_chain_neighbours_and_ignore_loners():
    step = 100 / 111_320
    points = [("a", 18.0, 73.0), ("b", 18.0 + step, 73.0), ("c", 18.0 + 2 * step, 73.0), ("far", 18.5, 73.0)]
    assert [sorted(g) for g in clusters(points, 120, 3)] == [["a", "b", "c"]]
    assert clusters(points, 50, 2) == []
    assert clusters([], 50, 2) == []


def test_match_needs_distance_and_looks_to_agree():
    def merged(metres, look):
        return match_score("pothole", metres, look, "clip-vit-b32")["merged"]

    assert merged(1, 0.9)
    assert merged(2, 0.75)  # same spot, other angle
    assert not merged(15, 0.78)  # down the road and looks different
    assert not merged(19, 0.9)  # looks the same, too far
    assert match_score("pothole", 2, None, "")["merged"]


def test_priority_explains_itself():
    alone, _ = score("garbage", 1, NOW, NOW, None, 0)
    urgent, factors = score("manhole", 8, NOW - timedelta(days=3), NOW, ("School", 20), 1)
    assert alone < 20 < 65 < urgent
    assert sum(f["points"] for f in factors) == urgent
    assert all(0 <= f["points"] <= f["max"] for f in factors)
    worst, _ = score("manhole", 10**6, NOW - timedelta(days=999), NOW, ("School", 0), 99)
    assert worst == 100
    assert time_to_fix(urgent) < time_to_fix(alone)


@pytest.mark.parametrize(
    ("chosen", "predicted", "confidence", "expected"),
    [
        (None, "pothole", 0.9, "pothole"),
        (None, "pothole", 0.3, None),
        (None, None, 0.95, None),  # clearly not a fault
        ("garbage", "pothole", 0.6, "garbage"),
        ("garbage", "pothole", 0.95, None),  # a person should look
        ("garbage", None, 0.95, None),
        ("garbage", None, 0.0, "garbage"),  # no model installed
    ],
)
def test_who_decides_the_category(chosen, predicted, confidence, expected):
    assert decide(chosen, predicted, confidence) == expected


def test_metadata_is_removed_but_gps_is_read():
    exif = Image.Exif()
    exif[0x010F] = "SecretPhone"
    exif[0x8825] = {1: "N", 2: (18.0, 31.0, 13.44), 3: "E", 4: (73.0, 51.0, 24.12)}
    raw = io.BytesIO()
    Image.new("RGB", (2400, 1200), "gray").save(raw, "JPEG", exif=exif)
    clean, gps = clean_photo(raw.getvalue())
    assert gps == (pytest.approx(18.5204, abs=1e-4), pytest.approx(73.8567, abs=1e-4))
    image = Image.open(io.BytesIO(clean))
    assert max(image.size) == 1600
    assert not image.getexif() and b"SecretPhone" not in clean


@pytest.mark.parametrize("data", [b"", b"not an image", b"GIF89a" + b"\0" * 50, b"\xff\xd8\xff\xe0broken"])
def test_bad_uploads_are_refused(data):
    with pytest.raises(Unprocessable):
        clean_photo(data)


def test_fallback_vector_separates_scenes():
    analyser, rng = BasicAnalyser(), random.Random(3)
    a, b = draw("pothole", rng), draw("streetlight", rng)
    va, vb = analyser.analyse(a).embedding, analyser.analyse(b).embedding
    assert similarity(va, va) == pytest.approx(1, abs=1e-3)
    assert similarity(va, vb) < 0.7


@pytest.mark.parametrize("key", ["../../etc/passwd", "a.jpg", "x" * 36 + ".jpg", ""])
def test_photo_keys_cannot_leave_the_folder(key):
    with pytest.raises(NotFound):
        LocalStore().get(key)


def test_s3_store():
    class Missing(Exception):
        pass

    class FakeS3:
        exceptions = type("E", (), {"NoSuchKey": Missing})
        files = {}

        def put_object(self, Bucket, Key, Body, ContentType):
            self.files[Key] = Body

        def get_object(self, Bucket, Key):
            if Key not in self.files:
                raise Missing
            return {"Body": io.BytesIO(self.files[Key])}

    store, key = S3Store(FakeS3()), "0" * 36 + ".jpg"
    with pytest.raises(NotFound):
        store.get(key)
    store.put(key, b"data")
    assert store.get(key) == b"data"
