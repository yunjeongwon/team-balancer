from typing import Annotated, Literal, TypedDict, Optional
from langgraph.graph import add_messages

class TeamState(TypedDict):
    messages: Annotated[list[dict], add_messages]

    # Input
    members_input: str
    members: list[str]
    must_link_groups_input: str
    must_link_groups: list[list[str]]
    cannot_link_groups_input: str
    cannot_link_groups: list[list[str]]
    default_score: int

    # Data
    member_scores: dict[str, int]
    member_traits: dict[str, dict[str, int]]  # {지표: {이름: 값}}
    member_score_sources: dict[str, Literal["registered", "default"]]
    score_source: str  # (확장: DB / API 구분)

    # Output
    team_a: list[str]
    team_b: list[str]
    score_diff: int
    output_reason: str

    # Feedback
    feedback: Optional[str]
    request_must_link: list[list[str]]  # 수정 요청으로 쌓인 조건
    request_cannot_link: list[list[str]]
    notice: str  # 요청을 반영하지 못했을 때 화면에 보일 이유
