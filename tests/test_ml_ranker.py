import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")  # training extras live in ml/requirements.txt
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import ranker  # noqa: E402


@pytest.fixture(scope="module")
def world():
    return ranker.World()


def test_compressed_reachability_matches_the_graph_engine(world):
    rng = np.random.default_rng(1)
    for share in (0.0, 0.3, 1.0):
        closed = frozenset(c for c in world.ids if rng.random() < share)
        statuses = {c: ranker.G.VERIFIED_CLOSED if c in closed else ranker.G.VERIFIED_OPEN for c in world.ids}
        expected = {s["settlement_id"] for s in ranker.G.isolated_settlements(world.graph, statuses)}
        assert world.reach.isolated(closed) == expected


def test_scenarios_are_seeded_and_features_hold_no_truth(world):
    a, b = world.scenario(3, 1), world.scenario(3, 1)
    assert np.array_equal(a["X"], b["X"]) and np.array_equal(a["grade"], b["grade"])
    assert a["X"].shape == (len(a["candidates"]), len(ranker.FEATURES))
    assert not np.array_equal(a["X"], world.scenario(4, 1)["X"])


def test_ranking_metrics():
    m = ranker.score_order(np.array([0, 0, 2, 0]), np.array([2, 0, 1, 3]))
    assert m["ndcg@5"] == 1.0 and m["inspections_to_first"] == 1.0 and m["missed_share@10"] == 0.0
