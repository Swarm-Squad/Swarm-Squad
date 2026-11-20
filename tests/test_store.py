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


def test_reset_and_reading_missing_tables():
    store.write("message", {"agent": ["A"], "message": ["all nominal"]})
    store.reset()
    assert store.read("message").empty
    assert store.read("never_written").empty
