import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments" / "sentinel"))

import run  # noqa: E402

from swarm_squad.scripts.sentinel import dataset  # noqa: E402


@pytest.mark.slow
def test_reproduces_every_result_with_language_features(sentinel_dir, rule_llm):
    dataset.generate("train", 10, seed=5, spoof_prob=0.9, jam_prob=0.9)
    dataset.supervise_all("train", rule_llm, progress=lambda _: None)
    dataset.generate("gen16", 2, seed=6, n_vehicles=16)

    run.main(["--quick"])

    results = sentinel_dir / "results"
    metrics = json.loads((results / "metrics.json").read_text())
    assert {r["features"] for r in metrics["binary"]} == {"numeric", "combined"}
    assert len(metrics["multiclass"]) == 2 * 8
    assert metrics["lrt"]["df"] > 0 and len(metrics["llm_vote"]) == 3
    assert {r["features"] for r in metrics["generalization"]} == {"numeric"}
    figures = {p.stem for p in (results / "figures").glob("*.png")}
    assert {
        "roc_pr_numeric",
        "roc_pr_combined",
        "confusion_combined",
        "lasso_path",
    } <= figures
    assert (results / "tables" / "summary.csv").exists()
