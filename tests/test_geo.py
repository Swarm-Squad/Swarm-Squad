import numpy as np

from swarm_squad import config, geo


def test_origin_maps_to_the_map_centre():
    lon, lat = geo.to_lonlat(0, 0)
    assert (lon, lat) == config.ORIGIN
    lon, lat = geo.to_lonlat(0, 110_540)
    assert np.isclose(lat - config.ORIGIN[1], 1.0)


def test_heading_speed_and_attitude():
    p = np.zeros((3, 3))
    v = [[0, 5, 0], [5, 0, 0], [0, -5, 0]]  # north, east, south
    a = [[0, 2, 0], [0, 0, 0], [3, 0, 0]]  # speeding up, steady, pushed east
    rows = geo.telemetry(p, v, a, status="nominal")
    assert rows["vehicle"].tolist() == [1, 2, 3]
    assert rows["yaw"].tolist() == [0.0, 90.0, 180.0]
    assert rows["speed"].tolist() == [5.0, 5.0, 5.0]
    assert rows.loc[0, "pitch"] < 0 and rows.loc[1, "pitch"] == 0
    assert (
        rows.loc[2, "roll"] < 0
    )  # east acceleration while heading south is a left bank
    assert (rows["status"] == "nominal").all()


def test_level_flight_without_acceleration():
    rows = geo.telemetry([[1, 2, 50]], [[1, 1, 0]], vehicle=[7])
    assert rows[["vehicle", "alt", "pitch", "roll"]].iloc[0].tolist() == [7, 50, 0, 0]
