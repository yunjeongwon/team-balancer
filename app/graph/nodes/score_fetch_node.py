import logging

from app.constants import DEFAULT_TRAIT, PLACEHOLDER_MEMBER
from app.graph.state import TeamState
from app.utils.load_scores import load_scores, load_traits

logger = logging.getLogger("team_balancer")

def score_fetch_node(state: TeamState) -> TeamState:
    members = state["members"]
    default_score = state["default_score"]
    scores = load_scores()

    member_scores = {}
    member_score_sources = {}
    for member in members:
        if member == PLACEHOLDER_MEMBER:
            member_scores[member] = 0
            member_score_sources[member] = "default"
        elif member in scores:
            member_scores[member] = scores[member]
            member_score_sources[member] = "registered"
        else:
            member_scores[member] = default_score
            member_score_sources[member] = "default"

    # 공석은 점수처럼 0으로 둔다. 그래야 인원이 적은 팀에 높은 사람이 간다.
    member_traits = {
        trait: {
            m: 0 if m == PLACEHOLDER_MEMBER else values.get(m, DEFAULT_TRAIT)
            for m in members
        }
        for trait, values in load_traits().items()
    }

    message = f"가중치 적용 완료"
    logger.info(message)

    return {
        "messages": [message],
        "member_scores": member_scores,
        "member_traits": member_traits,
        "member_score_sources": member_score_sources,
        "score_source": "data/scores.json",
    }
