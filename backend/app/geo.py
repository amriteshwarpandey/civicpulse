"""Distance search and clustering on latitude and longitude."""

import math
from collections import defaultdict

from sqlalchemy import Select, func, literal_column
from sqlalchemy.orm import Session

EARTH_M = 6_371_008.8
M_PER_DEGREE = 111_320
MIN_COS = math.cos(math.radians(70))


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(min(1.0, math.sqrt(a)))


def within(db: Session, query: Select, model, lat: float, lon: float, radius_m: float) -> list[tuple]:
    """Rows of `query` within a radius as (row, metres), nearest first.

    On PostgreSQL this is a PostGIS `ST_DWithin` on the GiST index from migration 0001. SQLite has
    no PostGIS, so it uses a bounding box on the (lat, lon) index and checks the distance here.
    """
    if db.get_bind().dialect.name == "postgresql":
        # Must match the indexed expression exactly, or PostgreSQL cannot use the index.
        table = model.__tablename__
        point = literal_column(f"(ST_SetSRID(ST_MakePoint({table}.lon, {table}.lat), 4326)::geography)")
        here = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326).op("::")(literal_column("geography"))
        metres = func.ST_Distance(point, here)
        rows = db.execute(
            query.add_columns(metres).where(func.ST_DWithin(point, here, radius_m)).order_by(metres)
        )
        return [(row, float(m)) for row, m in rows]
    d_lat = radius_m / M_PER_DEGREE
    d_lon = d_lat / max(0.01, math.cos(math.radians(lat)))
    rows = db.scalars(
        query.where(model.lat.between(lat - d_lat, lat + d_lat), model.lon.between(lon - d_lon, lon + d_lon))
    )
    near = [(row, distance_m(lat, lon, row.lat, row.lon)) for row in rows]
    return sorted((pair for pair in near if pair[1] <= radius_m), key=lambda pair: pair[1])


def cells_around(lat: float, lon: float, size_m: float = 60) -> list[int]:
    """Ids of the 3x3 grid cells around a point, sorted.

    Any two points closer than `size_m` share at least one of these cells, so locking all nine
    makes nearby reports wait for each other while the rest of the city carries on.
    """
    row = math.floor(lat * M_PER_DEGREE / size_m)
    # One column width for the whole map, wide enough to hold size_m up to 70 degrees of latitude.
    column = math.floor(lon * M_PER_DEGREE * MIN_COS / size_m)
    return sorted((row + i) * 100_000_007 + (column + j) for i in (-1, 0, 1) for j in (-1, 0, 1))


def clusters(points: list[tuple[str, float, float]], radius_m: float, min_size: int) -> list[list[str]]:
    """Group points that chain together within a radius (DBSCAN with every point a core point)."""
    d_lat = radius_m / M_PER_DEGREE
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    cos = max(0.01, math.cos(math.radians(max((abs(p[1]) for p in points), default=0))))
    for i, (_, lat, lon) in enumerate(points):
        grid[(math.floor(lat / d_lat), math.floor(lon * cos / d_lat))].append(i)
    parent = list(range(len(points)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for (r, c), members in grid.items():
        nearby = [j for dr in (-1, 0, 1) for dc in (-1, 0, 1) for j in grid.get((r + dr, c + dc), ())]
        for i in members:
            for j in nearby:
                if i < j and root(i) != root(j) and distance_m(*points[i][1:], *points[j][1:]) <= radius_m:
                    parent[root(j)] = root(i)
    groups: dict[int, list[str]] = defaultdict(list)
    for i, point in enumerate(points):
        groups[root(i)].append(point[0])
    return sorted((g for g in groups.values() if len(g) >= min_size), key=len, reverse=True)
