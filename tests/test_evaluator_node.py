from app.graph.nodes.evaluator_node import evaluator_node
from app.exceptions.validation import ValidationError
from app.utils.validate_team_result import validate_team_result
import pytest


class _EvaluatorShouldNotRun:
    def invoke(self, _prompt):
        raise AssertionError("점수 차이가 최적값보다 크면 LLM 평가 전에 실패해야 합니다.")


def test_evaluator_rejects_a_team_split_worse_than_the_best_score_balance():
    member_scores = {"a": 7, "b": 6, "c": 5, "d": 4, "e": 3, "f": 2}

    result = evaluator_node(
        {
            "members": list(member_scores),
            "member_scores": member_scores,
            "team_a": ["a", "b", "c"],
            "team_b": ["d", "e", "f"],
            "must_link_groups": [],
            "cannot_link_groups": [],
        },
        _EvaluatorShouldNotRun(),
    )

    assert result["evaluation_status"] == "FAIL"
    assert "현재 9점 차이" in result["evaluation_reason"]
    assert "최소 점수 차이는 1점" in result["evaluation_reason"]


def test_evaluator_replaces_a_second_unbalanced_attempt_with_optimal_teams():
    member_scores = {"a": 7, "b": 6, "c": 5, "d": 4, "e": 3, "f": 2}

    result = evaluator_node(
        {
            "members": list(member_scores),
            "member_scores": member_scores,
            "team_a": ["a", "b", "c"],
            "team_b": ["d", "e", "f"],
            "must_link_groups": [],
            "cannot_link_groups": [],
            "evaluation_count": 1,
        },
        _EvaluatorShouldNotRun(),
    )

    assert result["evaluation_status"] == "PASS"
    assert result["score_diff"] == 1
    assert "코드 기반 최적 균형 조합" in result["evaluation_reason"]


@pytest.mark.parametrize("team_a, team_b, must, cannot", [
    (["a"], ["b", "c", "d"], [], []),
    (["a"], ["b"], [], []),
    (["a", "b"], ["a", "c"], [], []),
    (["a", "x"], ["b", "c"], [], []),
    (["a", "b"], ["c", "d"], [["a", "c"]], []),
    (["a", "b"], ["c", "d"], [], [["a", "b"]]),
])
@pytest.mark.parametrize("attempt", [0, 1])
def test_hard_violations_retry_once_then_return_valid_code_teams(
    team_a, team_b, must, cannot, attempt
):
    scores = dict.fromkeys("abcd", 3)
    result = evaluator_node({
        "members": list(scores), "member_scores": scores,
        "team_a": team_a, "team_b": team_b,
        "must_link_groups": must, "cannot_link_groups": cannot,
        "evaluation_count": attempt,
    }, _EvaluatorShouldNotRun())
    assert result["evaluation_count"] == attempt + 1
    if attempt == 0:
        assert result["evaluation_status"] == "FAIL"
        assert "team_a" not in result
    else:
        assert result["evaluation_status"] == "PASS"
        assert result["score_diff"] == 0
        assert validate_team_result(
            list(scores), result["team_a"], result["team_b"], must, cannot
        ).status == "PASS"
        assert "대체" in result["evaluation_reason"]


@pytest.mark.parametrize("team_a", [
    ["m0", "m1", "m2", "m3", "m4", "m5"],  # 발행문 반례: 6·7점 모두 반대편
    ["m0", "m1", "m2", "m3", "m7", "m11"],  # 고득점은 반반이나 누적 분배가 나쁨
])
@pytest.mark.parametrize("attempt", [0, 1])
def test_distribution_worse_than_code_optimum_retries_then_falls_back(team_a, attempt):
    scores = {f"m{i}": s for i, s in enumerate([3,4,4,5,5,5,1,3,4,5,6,7])}
    result = evaluator_node({
        "members": list(scores), "member_scores": scores,
        "team_a": team_a, "team_b": [m for m in scores if m not in team_a],
        "must_link_groups": [], "cannot_link_groups": [],
        "evaluation_count": attempt,
    }, _EvaluatorShouldNotRun())
    assert "분배" in result["evaluation_reason"]
    if attempt == 0:
        assert result["evaluation_status"] == "FAIL"
    else:
        assert result["evaluation_status"] == "PASS"
        assert result["score_diff"] == 0
        assert sum(scores[m] >= 6 for m in result["team_a"]) == 1
        assert sum(scores[m] >= 6 for m in result["team_b"]) == 1
        # 5점 이상 누적 인원도 3:3이어야 한다.
        assert sum(scores[m] >= 5 for m in result["team_a"]) == 3
        assert sum(scores[m] >= 5 for m in result["team_b"]) == 3


@pytest.mark.parametrize("malformed", [False, True])
def test_evaluator_raises_a_domain_error_if_code_fallback_is_impossible(malformed):
    with pytest.raises(ValidationError, match="유효한 팀 조합"):
        evaluator_node({
            "members": list("abcd"),
            "member_scores": {"a": 7, "b": 1, "c": 1, "d": 1},
            "team_a": ["a"] if malformed else ["a", "b"],
            "team_b": ["b", "c", "d"] if malformed else ["c", "d"],
            "must_link_groups": [], "cannot_link_groups": [],
            "evaluation_count": 1,
        }, _EvaluatorShouldNotRun())
