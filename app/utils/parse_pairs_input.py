from app.exceptions.validation import ValidationError


def parse_group_input(groups_input: str, delimiter: str) -> list[list[str]]:
    groups = []
    for group in groups_input.split(","):
        group = group.strip()
        if not group:
            continue

        members = [m.strip() for m in group.split(delimiter) if m.strip()]
        if len(members) < 2:
            # 조용히 버리면 묶음·분리가 무시된 팀이 나온다.
            raise ValidationError(
                f"'{group}' 조건을 읽지 못했습니다. 묶음은 A-B, 분리는 A/B 로 적어주세요"
            )
        groups.append(members)
    
    return groups