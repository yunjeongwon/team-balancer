from langgraph.types import Command

import app.graph.builder as builder_mod
import app.graph.nodes.score_fetch_node as score_fetch_mod
from app.schemas.constraint_schema import RequestConstraints
from app.utils.validate_team_result import validate_team_result


def _start(members, must="", cannot="", thread="t"):
    app = builder_mod.graph_builder()
    config = {"configurable": {"thread_id": thread}}
    app.invoke(
        {
            "members_input": members,
            "must_link_groups_input": must,
            "cannot_link_groups_input": cannot,
            "default_score": 4,
        },
        config=config,
    )
    return app, config


def _revise(app, config, feedback="요청"):
    app.invoke(Command(resume=feedback), config=config)
    return app.get_state(config)


def _together(values, *names):
    return any(set(names) <= set(values[k]) for k in ("team_a", "team_b"))


def test_initial_generation_builds_valid_teams_without_llm(fake_llm):
    app, config = _start(
        "강병의 김성인 김형욱 박규원 박종민 선윤호 양창온 윤성빈 장진석 "
        "정재훈 조환준 최한성 정윤재 박찬준 권순우 웜뱃 셋텟난뉘 세훈",
        must="박규원-박종민",
        cannot="박종민/권순우, 조환준/김성인",
    )
    values = app.get_state(config).values

    assert fake_llm.prompts == []
    assert validate_team_result(
        values["members"], values["team_a"], values["team_b"],
        values["must_link_groups"], values["cannot_link_groups"],
    ).status == "PASS"
    assert values["score_diff"] == 1


def test_requested_constraint_is_always_applied_and_accumulates(fake_llm):
    fake_llm.responses = [
        RequestConstraints(must_link=[["a", "b"]]),
        RequestConstraints(must_link=[["a", "b"]], cannot_link=[["c", "d"]]),
    ]
    app, config = _start("a b c d e f g h")

    first = _revise(app, config).values
    assert _together(first, "a", "b")
    second = _revise(app, config)

    assert second.next == ("human_approval",)
    assert _together(second.values, "a", "b")
    assert not _together(second.values, "c", "d")
    assert "['a', 'b']" in fake_llm.prompts[-1][-1].content


def test_impossible_request_keeps_previous_team_and_explains(fake_llm, monkeypatch):
    monkeypatch.setattr(score_fetch_mod, "load_scores", lambda: {"a": 7, "b": 7, "c": 1, "d": 1})
    fake_llm.responses = [RequestConstraints(must_link=[["a", "b"]])]
    app, config = _start("a b c d")
    before = app.get_state(config).values

    after = _revise(app, config).values

    assert (after["team_a"], after["team_b"]) == (before["team_a"], before["team_b"])
    assert "이전 팀을 유지" in after["notice"]
    assert after["request_must_link"] == []


def test_unsupported_request_keeps_previous_team(fake_llm):
    fake_llm.responses = [RequestConstraints(unsupported="팀 색은 지정할 수 없습니다.")]
    app, config = _start("a b c d")
    before = app.get_state(config).values

    after = _revise(app, config).values

    assert after["team_a"] == before["team_a"]
    assert "팀 색" in after["notice"]


def test_unknown_name_is_reported(fake_llm):
    fake_llm.responses = [RequestConstraints(must_link=[["a", "z"]])]
    app, config = _start("a b c d")

    assert "z" in _revise(app, config).values["notice"]


def test_minimal_change_keeps_team_colors_and_reshuffle_changes_split(fake_llm):
    app, config = _start("a b c d e f g h")
    before = app.get_state(config).values
    mate = next(m for m in before["team_a"] if m != before["team_a"][0])
    fake_llm.responses = [
        RequestConstraints(must_link=[[before["team_a"][0], mate]]),
        RequestConstraints(must_link=[[before["team_a"][0], mate]], reshuffle=True),
    ]

    same = _revise(app, config).values
    assert set(same["team_a"]) == set(before["team_a"])

    shuffled = _revise(app, config).values
    assert set(shuffled["team_a"]) not in (set(same["team_a"]), set(same["team_b"]))
