import logging

from app.exceptions.validation import ValidationError
from app.graph.state import TeamState
from app.utils.build_balanced_teams import build_balanced_teams
from app.utils.build_request_prompt import build_request_prompt

logger = logging.getLogger("team_balancer")


def team_generator_node(state: TeamState, structured_llm) -> TeamState:
    """팀은 항상 코드가 계산한다. LLM은 수정 요청을 조건으로 번역할 때만 쓴다."""
    logger.info("팀 생성 중 ..")

    if state.get("feedback"):
        return _revise(state, structured_llm)

    try:
        result = build_balanced_teams(
            members=state["members"],
            member_scores=state["member_scores"],
            must_link_groups=state["must_link_groups"],
            cannot_link_groups=state["cannot_link_groups"],
            member_traits=state.get("member_traits"),
        )
    except ValueError as error:
        raise ValidationError(str(error)) from error

    logger.info("팀 생성 완료")
    return {
        "messages": ["팀 생성 완료"],
        **_team_values(result),
        "request_must_link": [],
        "request_cannot_link": [],
        "notice": "",
    }


def _revise(state: TeamState, structured_llm) -> TeamState:
    members = state["members"]
    previous_must = state.get("request_must_link", [])
    previous_cannot = state.get("request_cannot_link", [])

    request = structured_llm.invoke(
        build_request_prompt(
            members,
            state["team_a"],
            state["team_b"],
            previous_must,
            previous_cannot,
            state["feedback"],
        )
    )
    logger.info(f"request========= {request}")

    notices = [request.unsupported.strip()] if request.unsupported.strip() else []
    names = {n for group in request.must_link + request.cannot_link for n in group}
    unknown = sorted(names - set(members))
    if unknown:
        notices.append(f"명단에 없는 이름은 반영하지 못했습니다: {', '.join(unknown)}")
    must, cannot = (
        [g for g in groups if len(g) >= 2 and set(g) <= set(members)]
        for groups in (request.must_link, request.cannot_link)
    )

    changed = (must, cannot) != (previous_must, previous_cannot)
    if not changed and not request.reshuffle:
        notices = notices or ["요청에서 바꿀 조건을 찾지 못했습니다."]
        return _keep(notices)

    try:
        result = build_balanced_teams(
            members=members,
            member_scores=state["member_scores"],
            must_link_groups=state["must_link_groups"] + must,
            cannot_link_groups=state["cannot_link_groups"] + cannot,
            previous_team_a=state["team_a"],
            reshuffle=request.reshuffle,
            member_traits=state.get("member_traits"),
        )
    except ValueError as error:
        return _keep(notices + [f"요청대로는 팀을 만들 수 없습니다. {error}"])

    previous = set(state["team_a"])
    if request.reshuffle and previous in (set(result.team_a), set(result.team_b)):
        notices.append("이 조건에서 가장 균형 잡힌 조합은 하나뿐이라 팀이 같습니다.")

    logger.info("팀 생성 완료")
    return {
        "messages": ["팀 생성 완료"],
        **_team_values(result),
        "request_must_link": must,
        "request_cannot_link": cannot,
        "notice": " ".join(notices),
    }


def _keep(notices: list[str]) -> TeamState:
    """팀과 기존 요청 조건은 그대로 두고 이유만 알린다."""
    return {
        "messages": ["팀 유지"],
        "notice": "이전 팀을 유지합니다. " + " ".join(notices),
    }


def _team_values(result) -> TeamState:
    return {
        "team_a": result.team_a,
        "team_b": result.team_b,
        "score_diff": result.score_diff,
        "output_reason": result.reason,
    }
