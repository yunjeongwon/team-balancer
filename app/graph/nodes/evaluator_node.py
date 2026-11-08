import logging

from app.exceptions.validation import ValidationError
from app.graph.state import TeamState
from app.schemas.evaluation_schema import EvaluationSchema
from app.utils.build_balanced_teams import (
    _high_score_count_diff,
    _score_distribution_key,
    build_balanced_teams,
)
from app.utils.compute_team_score_sum import compute_team_score_sum
from app.utils.build_evaluator_prompt import build_evaluator_prompt
from app.utils.group_members_by_score import group_members_by_score
from app.utils.validate_team_result import validate_team_result

logger = logging.getLogger("team_balancer")

def evaluator_node(state: TeamState, structured_llm) -> TeamState:
    members = state["members"]
    member_scores = state["member_scores"]
    team_a = state["team_a"]
    team_b = state["team_b"]
    must_link_groups = state["must_link_groups"]
    cannot_link_groups = state["cannot_link_groups"]
    feedback = state.get("feedback", "")
    evaluation_count = state.get("evaluation_count", 0)

    hard_validation = validate_team_result(
        members,
        team_a,
        team_b,
        must_link_groups,
        cannot_link_groups,
    )

    optimal_result = None
    if hard_validation.status == "PASS" or evaluation_count >= 1:
        try:
            optimal_result = build_balanced_teams(
                members=members,
                member_scores=member_scores,
                must_link_groups=must_link_groups,
                cannot_link_groups=cannot_link_groups,
            )
        except ValueError as error:
            raise ValidationError(str(error)) from error

    reason = None
    if hard_validation.status == "FAIL":
        reason = hard_validation.reason
    else:
        team_a_score_sum = compute_team_score_sum(team_a, member_scores)
        team_b_score_sum = compute_team_score_sum(team_b, member_scores)
        score_diff = abs(team_a_score_sum - team_b_score_sum)
        if score_diff > optimal_result.score_diff:
            reason = (
                f"점수 차이 불균형: 현재 {score_diff}점 차이지만, "
                f"제약 조건을 만족하는 최소 점수 차이는 {optimal_result.score_diff}점입니다."
            )
        elif _high_score_count_diff(team_a, team_b, member_scores) > 1:
            reason = "고득점 분배 불균형: 6점 이상 인원 차이가 1명을 초과합니다."
        else:
            distribution_key = _score_distribution_key(team_a, team_b, member_scores)
            optimal_key = _score_distribution_key(
                optimal_result.team_a, optimal_result.team_b, member_scores
            )
            if distribution_key > optimal_key:
                reason = (
                    "누적 점수대 분배 불균형: 높은 점수부터 센 누적 인원 차이가 "
                    f"현재 {distribution_key}, 코드 최적 {optimal_key}입니다."
                )

    if reason is not None:
        message = f"'{evaluation_count + 1}번째' 검증 완료"
        logger.info(message)
        logger.info(reason)

        if evaluation_count >= 1:
            fallback_reason = (
                f"{reason} 재생성 한도에 도달해 코드 기반 최적 균형 조합으로 대체했습니다."
            )
            logger.info(fallback_reason)
            return {
                "messages": [message],
                "team_a": optimal_result.team_a,
                "team_b": optimal_result.team_b,
                "score_diff": optimal_result.score_diff,
                "output_reason": optimal_result.reason,
                "evaluation_status": "PASS",
                "evaluation_reason": fallback_reason,
                "evaluation_count": evaluation_count + 1,
            }

        return {
            "messages": [message],
            "evaluation_status": "FAIL",
            "evaluation_reason": reason,
            "evaluation_count": evaluation_count + 1,
        }

    logger.info(f"team_a_score_sum={team_a_score_sum} team_b_score_sum={team_b_score_sum}")

    score_groups = group_members_by_score(members, member_scores)
    prompt = build_evaluator_prompt(
            members,
            score_groups,
            must_link_groups,
            cannot_link_groups,
            feedback,
            team_a,
            team_b,
            team_a_score_sum,
            team_b_score_sum,
    )

    logger.info(f"'{evaluation_count + 1}번째' 검증 중 ..")

    res = structured_llm.invoke(prompt)
    final_evaluation = EvaluationSchema(
        status="PASS",
        reason=f"{hard_validation.reason}. {res.reason}",
    )

    message = f"'{evaluation_count + 1}번째' 검증 완료"
    logger.info(message)
    logger.info(final_evaluation)

    return {
        "messages": [message],
        "evaluation_status": final_evaluation.status,
        "evaluation_reason": final_evaluation.reason,
        "evaluation_count": evaluation_count + 1
    }
