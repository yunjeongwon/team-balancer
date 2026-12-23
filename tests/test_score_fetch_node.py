import app.graph.nodes.score_fetch_node as score_fetch_mod
import pytest

from app.constants import PLACEHOLDER_MEMBER
from app.graph.nodes.input_node import input_node
from app.utils.build_balanced_teams import build_balanced_teams


def test_score_fetch_preserves_registered_and_default_score_sources(monkeypatch):
    monkeypatch.setattr(score_fetch_mod, "load_scores", lambda: {"등록된": 3})

    result = score_fetch_mod.score_fetch_node(
        {"members": ["등록된", "미등록"], "default_score": 3}
    )

    assert result["member_scores"] == {"등록된": 3, "미등록": 3}
    assert result["member_score_sources"] == {
        "등록된": "registered",
        "미등록": "default",
    }


@pytest.mark.parametrize("default_score", [2, 3, 5])
@pytest.mark.parametrize("registered_vacancy", [False, True])
def test_odd_roster_displayed_totals_differ_by_at_most_one(
    monkeypatch, default_score, registered_vacancy
):
    scores = {"a": 7, "b": 6, "c": 5, "d": 4, "e": 3}
    if registered_vacancy:
        scores[PLACEHOLDER_MEMBER] = 7
    monkeypatch.setattr(score_fetch_mod, "load_scores", lambda: scores)
    state = input_node({
        "members_input": "a b c d e",
        "must_link_groups_input": "",
        "cannot_link_groups_input": "",
    })
    fetched = score_fetch_mod.score_fetch_node({**state, "default_score": default_score})
    member_scores = fetched["member_scores"]
    result = build_balanced_teams(state["members"], member_scores, [], [])
    # app/main.py와 같이 공석을 제외한 실제 화면 총점.
    displayed_a = sum(member_scores[m] for m in result.team_a if m != PLACEHOLDER_MEMBER)
    displayed_b = sum(member_scores[m] for m in result.team_b if m != PLACEHOLDER_MEMBER)
    assert abs(displayed_a - displayed_b) <= 1
    assert member_scores[PLACEHOLDER_MEMBER] == 0
    assert fetched["member_score_sources"][PLACEHOLDER_MEMBER] == "default"


def test_traits_default_to_middle_and_vacancy_is_zero(monkeypatch):
    from app.constants import PLACEHOLDER_MEMBER
    from app.graph.nodes import score_fetch_node as node

    monkeypatch.setattr(node, "load_scores", lambda: {})
    monkeypatch.setattr(node, "load_traits", lambda: {"activity": {"a": 3}, "teamwork": {}})

    traits = node.score_fetch_node(
        {"members": ["a", "b", PLACEHOLDER_MEMBER], "default_score": 3}
    )["member_traits"]

    assert traits["activity"] == {"a": 3, "b": 2, PLACEHOLDER_MEMBER: 0}
    assert traits["teamwork"] == {"a": 2, "b": 2, PLACEHOLDER_MEMBER: 0}
