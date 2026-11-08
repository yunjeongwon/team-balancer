from dataclasses import dataclass
from itertools import combinations
import random

from app.utils.compute_team_score_sum import compute_team_score_sum
from app.utils.validate_team_result import validate_team_result

# D-1의 6·7점 고득점층은 인원 차이를 최대 1명으로 고정한다.
HIGH_SCORE_THRESHOLD = 6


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
) -> BalancedTeamResult:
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
        if score_diff > 1 or _high_score_count_diff(team_a, team_b, member_scores) > 1:
            continue
        score_balance_key = _score_distribution_key(team_a, team_b, member_scores)
        sort_key = (score_diff, score_balance_key)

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
            "유효한 팀 조합을 찾을 수 없습니다. "
            "묶음·분리·동일 인원·총점차 1 이하·6점 이상 인원차 1 이하를 동시에 만족해야 합니다."
        )

    return random.choice(best_results)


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
