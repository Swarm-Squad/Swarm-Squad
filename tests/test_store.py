import numpy as np
import pandas as pd
import pytest

from swarm_squad import config, store


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "store.db")
    store.init()


def test_snapshot_tables_are_replaced():
    store.write("telemetry", {"vehicle": [1, 2], "lon": [-81.0, -81.1]})
    store.write(
        "telemetry", {"vehicle": np.array([3], dtype="int16"), "speed": np.float32(2.5)}
    )
    assert store.read("telemetry").to_dict("records") == [{"vehicle": 3, "speed": 2.5}]


def test_log_tables_append_and_keep_missing_values():
    store.write(
        "event", pd.DataFrame({"t": [1.0], "vehicle": [np.nan], "text": ["jammer on"]})
    )
    store.write(
        "event", pd.DataFrame({"t": [2.0], "vehicle": [4.0], "text": ["UAV 4 flagged"]})
    )
    events = store.read("event")
    assert events["text"].tolist() == ["jammer on", "UAV 4 flagged"]
    assert events["vehicle"].isna().tolist() == [True, False]


def test_begin_clears_the_previous_run():
    store.write("mission", {"scenario": ["sentinel"], "route": ["[[0, 0]]"]})
    store.write("message", {"agent": ["A"], "message": ["UAV 3 looks spoofed"]})
    store.write("metric", {"t": [1.0], "Jn": [0.9]})
    store.begin("boids", boids=50)
    assert store.read("mission").to_dict("records") == [
        {"scenario": "boids", "boids": 50}
    ]
    assert store.read("message").empty and store.read("metric").empty


def test_reset_and_reading_missing_tables():
    store.write("message", {"agent": ["A"], "message": ["all nominal"]})
    store.reset()
    assert store.read("message").empty
    assert store.read("never_written").empty


def test_quoted_identifiers_keep_readable_and_special_names():
    store.write(
        "metric",
        pd.DataFrame({"GNSS/range residual, mean (m)": [1.5], 'odd"name': [2]}),
    )
    metric = store.read("metric")
    assert metric["GNSS/range residual, mean (m)"].tolist() == [1.5]
    assert metric['odd"name'].tolist() == [2]
    store.write('telemetry"; DROP TABLE metric; --', {"vehicle": [1]})
    assert store.read("metric")['odd"name'].tolist() == [2]
