from langchain_core.messages import HumanMessage, SystemMessage


def build_request_prompt(
    members: list[str],
    team_a: list[str],
    team_b: list[str],
    request_must_link: list[list[str]],
    request_cannot_link: list[list[str]],
    feedback: str,
):
    return [
        SystemMessage(content="""당신은 풋살 팀 수정 요청을 조건으로 번역합니다. 팀을 직접 짜지 않습니다.

- 결과의 must_link, cannot_link 는 지금까지의 요청 조건에 이번 요청을 반영한 전체 목록입니다.
  이번 요청이 취소하거나 뒤집는 기존 조건은 빼고, 나머지는 그대로 둡니다.
- 이름은 members 에 있는 그대로 씁니다.
- "A와 B를 맞바꿔"는 A를 B의 현재 팀원 한 명과, B를 A의 현재 팀원 한 명과 must_link 로 묶습니다.
- "다시 섞어줘"처럼 새 조합을 원하면 reshuffle 을 true 로 합니다.
- 팀 색 지정, 점수 변경처럼 위 조건으로 표현할 수 없는 부분은 unsupported 에 한국어 한 문장으로 적습니다."""),
        HumanMessage(content=f"""members: {members}
현재 블루팀: {team_a}
현재 골드팀: {team_b}
지금까지의 요청 조건 must_link: {request_must_link}
지금까지의 요청 조건 cannot_link: {request_cannot_link}

이번 요청: {feedback}"""),
    ]
