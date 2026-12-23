from dataclasses import dataclass
from itertools import combinations
import random

from app.utils.compute_team_score_sum import compute_team_score_sum
from app.utils.validate_team_result import validate_team_result

# D-1의 6·7점 고득점층은 인원 차이를 최대 1명으로 고정한다.
HIGH_SCORE_THRESHOLD = 6
# 활동량·팀워크를 맞추기 위해 허용하는 팀 총점 차.
MAX_SCORE_DIFF = 2


@dataclass(frozen=True)
class BalancedTeamResult:
    team_a: list[str]
    team_b: list[str]
    score_diff: int
    reason: str


def build_balanced_teams(
    members: list[str],
    member_scores: dict[str, int],
    must_link_groups: list[list[str]],
    cannot_link_groups: list[list[str]],
    previous_team_a: list[str] | None = None,
    reshuffle: bool = False,
    member_traits: dict[str, dict[str, int]] | None = None,
) -> BalancedTeamResult:
    """previous_team_a 를 주면 동점 후보 중 이전과 가장 비슷한 팀을 고른다.
    reshuffle 이면 반대로 이전과 같은 조합을 피한다."""
    team_size = len(members) // 2
    best_sort_key = None
    best_results = []

    for team_a_tuple in combinations(members, team_size):
        team_a = list(team_a_tuple)
        team_a_set = set(team_a)
        team_b = [member for member in members if member not in team_a_set]

        validation = validate_team_result(
            members=members,
            team_a=team_a,
            team_b=team_b,
            must_link_groups=must_link_groups,
            cannot_link_groups=cannot_link_groups,
        )
        if validation.status == "FAIL":
            continue

        team_a_score_sum = compute_team_score_sum(team_a, member_scores)
        team_b_score_sum = compute_team_score_sum(team_b, member_scores)
        score_diff = abs(team_a_score_sum - team_b_score_sum)
        if score_diff > MAX_SCORE_DIFF or _high_score_count_diff(team_a, team_b, member_scores) > 1:
            continue
        score_balance_key = _score_distribution_key(team_a, team_b, member_scores)
        # 점수는 허용 범위 안이면 되고, 그 안에서 활동량·팀워크 균형을 가장 먼저 본다.
        trait_diffs = [
            abs(
                compute_team_score_sum(team_a, values)
                - compute_team_score_sum(team_b, values)
            )
            for values in (member_traits or {}).values()
        ]
        trait_key = (max(trait_diffs, default=0), sum(trait_diffs))
        sort_key = (trait_key, score_diff, score_balance_key)

        if best_sort_key is None or sort_key < best_sort_key:
            best_sort_key = sort_key
            best_results = []

        if sort_key == best_sort_key:
            best_results.append(
                BalancedTeamResult(
                    team_a=team_a,
                    team_b=team_b,
                    score_diff=score_diff,
                    reason=(
                        "코드 기반 조합 탐색으로 모든 Hard Constraint를 만족하는 팀을 생성했습니다. "
                        f"team_a_score_sum={team_a_score_sum}, team_b_score_sum={team_b_score_sum}, "
                        f"score_diff={score_diff}"
                    ),
                )
            )

    if not best_results:
        raise ValueError(
            _explain_no_valid_teams(
                members, member_scores, must_link_groups, cannot_link_groups
            )
        )

    if previous_team_a is None:
        return random.choice(best_results)

    previous = set(previous_team_a)

    def overlap(result: BalancedTeamResult) -> int:
        return max(len(previous & set(result.team_a)), len(previous & set(result.team_b)))

    if reshuffle:
        different = [r for r in best_results if overlap(r) < len(previous)]
        return random.choice(different or best_results)

    closest = max(overlap(r) for r in best_results)
    chosen = random.choice([r for r in best_results if overlap(r) == closest])
    # 팀 색이 뒤바뀌어 보이지 않게 이전 블루팀과 더 겹치는 쪽을 team_a 로 둔다.
    if len(previous & set(chosen.team_b)) > len(previous & set(chosen.team_a)):
        chosen = BalancedTeamResult(
            chosen.team_b, chosen.team_a, chosen.score_diff, chosen.reason
        )
    return chosen


def _explain_no_valid_teams(
    members: list[str],
    member_scores: dict[str, int],
    must_link_groups: list[list[str]],
    cannot_link_groups: list[list[str]],
) -> str:
    """실패 분기에서만 다시 열거해 막힌 조건과 입력 수정 가능성을 설명한다."""
    min_score_diff = float("inf")
    min_high_diff = float("inf")
    min_high_when_score_balanced = float("inf")
    min_score_when_high_balanced = float("inf")
    possible_without_groups = False

    for team_a_tuple in combinations(members, len(members) // 2):
        team_a = list(team_a_tuple)
        team_a_set = set(team_a)
        team_b = [m for m in members if m not in team_a_set]
        if validate_team_result(members, team_a, team_b, [], []).status == "FAIL":
            continue
        score_diff = abs(
            compute_team_score_sum(team_a, member_scores)
            - compute_team_score_sum(team_b, member_scores)
        )
        high_diff = _high_score_count_diff(team_a, team_b, member_scores)
        if score_diff <= MAX_SCORE_DIFF and high_diff <= 1:
            possible_without_groups = True
        if validate_team_result(
            members, team_a, team_b, must_link_groups, cannot_link_groups
        ).status == "FAIL":
            continue
        min_score_diff = min(min_score_diff, score_diff)
        min_high_diff = min(min_high_diff, high_diff)
        if score_diff <= MAX_SCORE_DIFF:
            min_high_when_score_balanced = min(min_high_when_score_balanced, high_diff)
        if high_diff <= 1:
            min_score_when_high_balanced = min(min_score_when_high_balanced, score_diff)

    prefix = "유효한 팀 조합을 찾을 수 없습니다: "
    if min_score_diff == float("inf"):
        return (
            prefix + "묶음·분리·동일 인원 조건만으로도 가능한 조합이 없습니다; "
            "묶음·분리 입력과 명단 인원을 확인해주세요"
        )

    reasons = []
    if min_score_diff > MAX_SCORE_DIFF:
        reasons.append(f"총점차 {MAX_SCORE_DIFF} 이하가 불가능합니다 (가능한 최소 총점차 {min_score_diff}점)")
    if min_high_diff > 1:
        reasons.append(f"6점 이상 인원차 1 이하가 불가능합니다 (가능한 최소 인원차 {min_high_diff}명)")
    if not reasons:
        reasons.append(
            "총점차와 고득점 균형을 각각 맞출 수 있지만 동시에 만족할 수 없습니다: "
            f"총점차 ≤{MAX_SCORE_DIFF} 이면 6점 이상 차 최소 {min_high_when_score_balanced}명 · "
            f"6점 이상 ≤1 이면 총점차 최소 {min_score_when_high_balanced}점"
        )
    reasons.append(
        "묶음·분리 때문 — 묶음·분리 입력을 수정해주세요" if possible_without_groups
        else "명단의 점수 구성 때문 — 묶음·분리로는 고칠 수 없습니다"
    )
    return prefix + "; ".join(reasons)


def _score_distribution_key(
    team_a: list[str],
    team_b: list[str],
    member_scores: dict[str, int],
) -> tuple[int, ...]:
    score_values = sorted(set(member_scores.values()), reverse=True)
    differences = []

    for score in score_values:
        team_a_count = sum(1 for member in team_a if member_scores[member] >= score)
        team_b_count = sum(1 for member in team_b if member_scores[member] >= score)
        differences.append(abs(team_a_count - team_b_count))

    return tuple(differences)


def _high_score_count_diff(
    team_a: list[str], team_b: list[str], member_scores: dict[str, int]
) -> int:
    return abs(
        sum(member_scores[m] >= HIGH_SCORE_THRESHOLD for m in team_a)
        - sum(member_scores[m] >= HIGH_SCORE_THRESHOLD for m in team_b)
    )
