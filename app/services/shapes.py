import csv

from collections import defaultdict, Counter
from app.services.gtfs import GTFS_DIR

shapes_cache = {}
route_shapes_cache = {}

def load_shapes():

    shape_points = defaultdict(list)

    with open(
        GTFS_DIR / "shapes.txt",
        encoding="utf-8-sig",
        newline=""

    )as file:
        
        for row in csv.DictReader(file):

            shape_points[row["shape_id"]].append((
                int(row["shape_pt_sequence"]),
                float(row["shape_pt_lat"]),
                float(row["shape_pt_lon"])
            ))

    shapes_cache.clear()

    for shape_id, points in shape_points.items():
        
        points.sort(key=lambda point: point[0])

        shapes_cache[shape_id] = [
            [latitude, longitude]
            for _, latitude , longitude in points
        ]
    return shapes_cache

def load_route_shapes():

    route_shapes = defaultdict(Counter)

    with open(
        GTFS_DIR / "trips.txt",
        encoding="utf-8-sig",
        newline=""
    ) as file:
        
        for row in csv.DictReader(file):

            shape_id = row.get("shape_id")

            if shape_id in shapes_cache:

                route_shapes[row["route_id"]][shape_id] += 1

    route_shapes_cache.clear()

    for route_id, shapes in route_shapes.items():

        route_shapes_cache[route_id] = (
            shapes.most_common(1)[0][0]
        )

    return route_shapes_cache


def get_route_shape(route_id: str):

    shape_id = route_shapes_cache.get(route_id)

    if shape_id is None:
        return None

    coordinates = shapes_cache.get(shape_id, [])

    return {
        "route_id": route_id,
        "shape_id": shape_id,
        "total_points": len(coordinates),
        "coordinates": coordinates
    } 
            
