import app.utils.build_balanced_teams as balanced_teams_module
import re
import pytest
from app.utils.build_balanced_teams import _score_distribution_key, build_balanced_teams
from app.utils.validate_team_result import validate_team_result
from app.constants import PLACEHOLDER_MEMBER

_CROWDED_TIER_MEMBERS = [
    "송준호",
    "최한성",
    "권순우",
    "김대성",
    "김성인",
    "변석모",
    "유원종",
    "이민재",
    "조환준",
    "김동혁",
    "선윤호",
    "권진현",
    "강병의",
    "김한주",
    "윤재관",
    "빵찬",
    "으게게",
    "테오",
]
_CROWDED_TIER_SCORES = {
    "송준호": 3,
    "최한성": 6,
    "권순우": 2,
    "김대성": 5,
    "김성인": 3,
    "변석모": 4,
    "유원종": 5,
    "이민재": 2,
    "조환준": 3,
    "김동혁": 4,
    "선윤호": 7,
    "권진현": 4,
    "강병의": 5,
    "김한주": 7,
    "윤재관": 4,
    "빵찬": 3,
    "으게게": 3,
    "테오": 3,
}
_CROWDED_TIER_CANNOT_LINK = [["조환준", "김성인"], ["이민재", "권순우"]]


def test_builds_valid_teams_for_real_world_constraints():
    members = [
        "강병의",
        "김성인",
        "김형욱",
        "박규원",
        "박종민",
        "선윤호",
        "양창온",
        "윤성빈",
        "장진석",
        "정재훈",
        "조환준",
        "최한성",
        "정윤재",
        "박찬준",
        "권순우",
        "웜뱃",
        "셋텟난뉘",
        "세훈",
    ]
    member_scores = {
        "강병의": 4,
        "김성인": 3,
        "김형욱": 4,
        "박규원": 4,
        "박종민": 1,
        "선윤호": 7,
        "양창온": 6,
        "윤성빈": 6,
        "장진석": 4,
        "정재훈": 5,
        "조환준": 3,
        "최한성": 5,
        "정윤재": 4,
        "박찬준": 5,
        "권순우": 2,
        "웜뱃": 4,
        "셋텟난뉘": 4,
        "세훈": 4,
    }

    result = build_balanced_teams(
        members=members,
        member_scores=member_scores,
        must_link_groups=[["박규원", "박종민"]],
        cannot_link_groups=[["박종민", "권순우"], ["조환준", "김성인"]],
    )

    validation = validate_team_result(
        members=members,
        team_a=result.team_a,
        team_b=result.team_b,
        must_link_groups=[["박규원", "박종민"]],
        cannot_link_groups=[["박종민", "권순우"], ["조환준", "김성인"]],
    )
    assert validation.status == "PASS"
    assert len(result.team_a) == 9
    assert len(result.team_b) == 9
    assert result.score_diff == 1


def test_raises_when_constraints_make_balanced_split_impossible():
    members = ["a", "b", "c", "d"]
    member_scores = {member: 4 for member in members}

    try:
        build_balanced_teams(
            members=members,
            member_scores=member_scores,
            must_link_groups=[["a", "b", "c"]],
            cannot_link_groups=[],
        )
    except ValueError as error:
        assert "유효한 팀 조합을 찾을 수 없습니다" in str(error)
    else:
        raise AssertionError("Expected impossible constraints to raise ValueError")


def test_cumulative_distribution_keeps_lower_tiers_even_too():
    scores = {f"m{index}": 3 for index in range(6)}
    scores.update({"high1": 7, "high2": 7})
    even = _score_distribution_key(
        ["m0", "m1", "m2", "high1"], ["m3", "m4", "m5", "high2"], scores
    )
    uneven = _score_distribution_key(
        ["m0", "m1", "m2", "m3", "high1"], ["m4", "m5", "high2"], scores
    )
    assert even < uneven, "누적 인원 차이가 커지면 낮은 점수대도 더 나쁜 분배다"

    tier_split = _score_distribution_key(
        ["m0", "m1", "m2", "high1", "high2"], ["m3", "m4", "m5"], scores
    )
    assert tier_split > even, "2명뿐인 점수대는 여전히 1:1로 갈려야 한다"


def test_cumulative_distribution_preserves_diverse_valid_candidates(
    monkeypatch,
):
    captured = []

    def capture(candidates):
        captured.append(candidates)
        return candidates[0]

    monkeypatch.setattr(balanced_teams_module.random, "choice", capture)

    build_balanced_teams(
        members=_CROWDED_TIER_MEMBERS,
        member_scores=_CROWDED_TIER_SCORES,
        must_link_groups=[],
        cannot_link_groups=_CROWDED_TIER_CANNOT_LINK,
    )

    candidates = captured[0]
    three_point_members = {
        member for member, score in _CROWDED_TIER_SCORES.items() if score == 3
    }
    arrangements = {
        frozenset(set(candidate.team_a) & three_point_members)
        for candidate in candidates
    }
    assert len(candidates) == 1728
    assert len(arrangements) == 12

    for candidate in candidates:
        assert candidate.score_diff <= 1
        assert len(candidate.team_a) == len(candidate.team_b) == 9
        assert ("선윤호" in candidate.team_a) != ("김한주" in candidate.team_a)
        validation = validate_team_result(
            members=_CROWDED_TIER_MEMBERS,
            team_a=candidate.team_a,
            team_b=candidate.team_b,
            must_link_groups=[],
            cannot_link_groups=_CROWDED_TIER_CANNOT_LINK,
        )
        assert validation.status == "PASS"


def test_randomly_selects_among_equally_optimal_teams(monkeypatch):
    selections = []

    def select_last(candidates):
        selections.append(candidates)
        return candidates[-1]

    monkeypatch.setattr(balanced_teams_module.random, "choice", select_last)

    result = build_balanced_teams(
        members=["a", "b", "c", "d"],
        member_scores={"a": 3, "b": 3, "c": 3, "d": 3},
        must_link_groups=[],
        cannot_link_groups=[],
    )

    assert len(selections) == 1
    assert len(selections[0]) > 1
    assert result == selections[0][-1]
    assert result.score_diff == 0


def test_six_and_seven_point_counterexample_never_enters_optimal_candidates(monkeypatch):
    scores = {f"m{i}": score for i, score in enumerate([3,4,4,5,5,5,1,3,4,5,6,7])}
    captured = []

    def capture(candidates):
        captured.extend(candidates)
        return candidates[0]

    monkeypatch.setattr(balanced_teams_module.random, "choice", capture)
    build_balanced_teams(list(scores), scores, [], [])
    assert captured
    for candidate in captured:
        assert candidate.score_diff == 0
        assert sum(scores[m] >= 6 for m in candidate.team_a) == 1
        assert sum(scores[m] >= 6 for m in candidate.team_b) == 1


def test_distribution_counts_every_score_at_or_above_each_threshold():
    scores = {"a": 7, "b": 6, "c": 5, "d": 4, "e": 3, "f": 2}
    assert _score_distribution_key(["a", "d", "f"], ["b", "c", "e"], scores) == (
        1, 0, 1, 0, 1, 0
    )


@pytest.mark.parametrize("scores, must, cannot, cause, origin", [
    pytest.param(
        dict.fromkeys("abcd", 4), [["a", "b", "c"]], [],
        "묶음·분리·동일 인원 조건만으로도 가능한 조합이 없습니다", None,
        id="structural-must-link",
    ),
    pytest.param(
        dict.fromkeys("abcd", 4), [], [["a", "b", "c"]],
        "묶음·분리·동일 인원 조건만으로도 가능한 조합이 없습니다", None,
        id="structural-cannot-link",
    ),
    pytest.param(
        {"a": 7, "b": 1, "c": 1, "d": 1}, [], [],
        "총점차 2 이하가 불가능합니다 (가능한 최소 총점차 6점)",
        "명단의 점수 구성 때문 — 묶음·분리로는 고칠 수 없습니다",
        id="score-composition",
    ),
    pytest.param(
        {"a": 7, "b": 1, "c": 1, "d": 1}, [["b", "c"]], [],
        "총점차 2 이하가 불가능합니다 (가능한 최소 총점차 6점)",
        "명단의 점수 구성 때문 — 묶음·분리로는 고칠 수 없습니다",
        id="score-composition-even-with-groups",
    ),
    pytest.param(
        {"a": 5, "b": 5, "c": 3, "d": 3}, [["a", "b"]], [],
        "총점차 2 이하가 불가능합니다 (가능한 최소 총점차 4점)",
        "묶음·분리 때문 — 묶음·분리 입력을 수정해주세요",
        id="score-must-link",
    ),
    pytest.param(
        {"a": 5, "b": 5, "c": 3, "d": 3}, [], [["a", "c"], ["a", "d"]],
        "총점차 2 이하가 불가능합니다 (가능한 최소 총점차 4점)",
        "묶음·분리 때문 — 묶음·분리 입력을 수정해주세요",
        id="score-cannot-link",
    ),
    pytest.param(
        {"a": 7, "b": 7, "c": 1, "d": 1, "e": 4, "f": 4, "g": 4, "h": 4},
        [["a", "b"]], [],
        "6점 이상 인원차 1 이하가 불가능합니다 (가능한 최소 인원차 2명)",
        "묶음·분리 때문 — 묶음·분리 입력을 수정해주세요",
        id="high-tier-must-link",
    ),
    pytest.param(
        {"a": 7, "b": 7, "c": 1, "d": 1, "e": 4, "f": 4, "g": 4, "h": 4},
        [["a", "c", "d"]], [],
        "총점차 ≤2 이면 6점 이상 차 최소 2명 · 6점 이상 ≤1 이면 총점차 최소 6점",
        "묶음·분리 때문 — 묶음·분리 입력을 수정해주세요",
        id="joint-must-link",
    ),
])
def test_rejects_rosters_without_a_score_and_high_tier_balanced_split(
    scores, must, cannot, cause, origin
):
    with pytest.raises(ValueError, match=re.escape(cause)) as error:
        build_balanced_teams(list(scores), scores, must, cannot)
    message = str(error.value)
    assert message.startswith("유효한 팀 조합을 찾을 수 없습니다")
    assert not message.endswith(".")
    if origin is not None:
        assert origin in message


def test_success_does_not_enumerate_again_to_diagnose_failures(monkeypatch):
    validations = []

    def validate(*args, **kwargs):
        validations.append(1)
        return validate_team_result(*args, **kwargs)

    monkeypatch.setattr(balanced_teams_module, "validate_team_result", validate)
    result = build_balanced_teams(list("abcd"), dict.fromkeys("abcd", 3), [], [])
    assert result.score_diff == 0
    assert len(validations) == 6


def test_traits_are_balanced_among_equal_score_teams():
    members = list("abcdefgh")
    scores = {m: 4 for m in members}
    traits = {
        "activity": {m: 3 if m in "abcd" else 1 for m in members},
        "teamwork": {m: 3 if m in "abef" else 1 for m in members},
    }

    for _ in range(30):
        result = build_balanced_teams(members, scores, [], [], member_traits=traits)
        for values in traits.values():
            assert sum(values[m] for m in result.team_a) == sum(
                values[m] for m in result.team_b
            )


def test_traits_never_override_the_score_rules():
    members = list("abcd")
    scores = {"a": 7, "b": 7, "c": 1, "d": 1}
    traits = {"activity": {"a": 3, "c": 3, "b": 1, "d": 1}}

    result = build_balanced_teams(members, scores, [], [], member_traits=traits)

    assert result.score_diff == 0
    assert ("a" in result.team_a) != ("b" in result.team_a)


def test_trait_balance_comes_before_a_smaller_score_gap():
    # 점수차 0 으로 나누면 활동량이 벌어지고, 점수차 2 를 허용하면 0 이 된다.
    members = list("abcd")
    scores = {"a": 5, "b": 4, "c": 4, "d": 3}
    traits = {"activity": {"a": 3, "d": 3, "b": 1, "c": 1}}

    result = build_balanced_teams(members, scores, [], [], member_traits=traits)

    assert result.score_diff == 2
    assert sum(traits["activity"][m] for m in result.team_a) == 4
    assert sum(traits["activity"][m] for m in result.team_b) == 4


def test_score_gap_stays_minimal_when_traits_do_not_differ():
    members = list("abcd")
    scores = {"a": 5, "b": 4, "c": 4, "d": 3}
    traits = {"activity": dict.fromkeys(members, 2)}

    for _ in range(20):
        result = build_balanced_teams(members, scores, [], [], member_traits=traits)
        assert result.score_diff == 0
