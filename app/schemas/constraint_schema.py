from pydantic import BaseModel, Field


class RequestConstraints(BaseModel):
    must_link: list[list[str]] = Field(
        default_factory=list, description="같은 팀이어야 하는 이름 묶음들"
    )
    cannot_link: list[list[str]] = Field(
        default_factory=list, description="서로 다른 팀이어야 하는 이름 두 명씩"
    )
    reshuffle: bool = Field(default=False, description="팀을 새로 섞어 달라는 요청인지")
    unsupported: str = Field(
        default="", description="조건으로 표현할 수 없는 요청 부분. 없으면 빈 문자열"
    )
