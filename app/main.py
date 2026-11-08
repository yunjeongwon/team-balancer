import sys
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

# Streamlit Cloud는 레포 루트를 sys.path에 넣지 않으므로 app.* 임포트 전에 직접 추가한다.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langgraph.types import Command
import streamlit as st
from dotenv import load_dotenv
from app.auth import require_auth
from app.constants import PLACEHOLDER_MEMBER
from app.exceptions.validation import ValidationError
from app.graph.builder import graph_builder
from app.llm.model import get_default_model_route
from app.logging_config import configure_run_logging
from app.utils.compute_team_score_sum import compute_team_score_sum
from app.utils.load_scores import load_settings
from app.utils.parse_team_request import parse_team_request
from pathlib import Path
import os
import uuid

load_dotenv()

@st.cache_resource
def get_app(graph_code_stamp: tuple[tuple[str, int], ...], model_route: str):
    return graph_builder(model_route)


MODEL_ROUTE_LABELS = {
    "gemini": "Gemini 3.6 Flash",
    "gemini_lite": "Gemini 3.5 Flash-Lite",
    "gpt": "GPT",
}


def _model_route() -> str:
    if os.environ.get("USE_GPT") == "1":
        return "gpt"
    return st.session_state.get("model_route", get_default_model_route())


def _next_model_route(model_route: str) -> str | None:
    if model_route == "gemini":
        return "gemini_lite"
    if model_route == "gemini_lite":
        return "gpt"
    return None


def graph_code_stamp() -> tuple[tuple[str, int], ...]:
    project_root = Path(__file__).resolve().parent.parent
    graph_files = [
        "app/graph/builder.py",
        "app/graph/nodes/input_node.py",
        "app/graph/nodes/score_fetch_node.py",
        "app/graph/nodes/team_generator_node.py",
        "app/graph/nodes/evaluator_node.py",
        "app/graph/nodes/human_approval_node.py",
        "app/utils/build_balanced_teams.py",
        "app/utils/validate_team_result.py",
    ]

    return tuple(
        (file_path, (project_root / file_path).stat().st_mtime_ns)
        for file_path in graph_files
    )


def build_graph_input(team_request: str) -> dict:
    parsed_request = parse_team_request(team_request)
    return {
        "members_input": parsed_request["members_input"],
        "must_link_groups_input": parsed_request["must_link_groups_input"],
        "cannot_link_groups_input": parsed_request["cannot_link_groups_input"],
        "default_score": load_settings()["default_score"],
    }


def get_original_team_request(messages: list[dict]) -> str | None:
    """현재 세션이 보관한 최초 팀 구성 요청을 찾는다.

    InMemorySaver는 그래프 캐시가 재생성되면 비워질 수 있지만, Streamlit
    세션의 대화 기록은 남아 있을 수 있다. 이전 버전 세션도 복구할 수 있도록
    별도 세션 키가 없을 때는 대화 기록을 보조 수단으로 사용한다.
    """
    saved_request = st.session_state.get("team_request")
    if isinstance(saved_request, str) and saved_request.strip():
        return saved_request

    return next(
        (
            message["content"]
            for message in messages
            if message.get("role") == "user"
            and isinstance(message.get("content"), str)
            and "팀원" in message["content"]
        ),
        None,
    )


def build_team_message(values: dict, include_scores: bool = True) -> str:
    team_a_members = [m for m in values["team_a"] if m != PLACEHOLDER_MEMBER]
    team_b_members = [m for m in values["team_b"] if m != PLACEHOLDER_MEMBER]

    if include_scores:
        member_scores = values["member_scores"]
        # 이전 실행 상태에는 이 필드가 없을 수 있다. 점수 출처가 누락되면
        # 등록 점수가 아닌 기본 점수로 안전하게 표시한다.
        member_score_sources = values.get("member_score_sources", {})
        team_a = "\n".join(
            "- " + _format_member_with_score(
                member,
                member_scores,
                member_score_sources,
                values["default_score"],
            )
            for member in team_a_members
        )
        team_b = "\n".join(
            "- " + _format_member_with_score(
                member,
                member_scores,
                member_score_sources,
                values["default_score"],
            )
            for member in team_b_members
        )
        team_a_title = f"🔵 블루팀 (총점: {compute_team_score_sum(team_a_members, member_scores)})"
        team_b_title = f"🟡 골드팀 (총점: {compute_team_score_sum(team_b_members, member_scores)})"
    else:
        team_a = "\n".join(f"- {member}" for member in team_a_members)
        team_b = "\n".join(f"- {member}" for member in team_b_members)
        team_a_title = "🔵 블루팀"
        team_b_title = "🟡 골드팀"

    message = f"{team_a_title}\n\n{team_a}\n\n{team_b_title}\n\n{team_b}"

    if values.get("evaluation_status") == "FAIL":
        message += f"\n\n⚠️ 검증 실패 (자동 재시도 한도 도달)\n{values.get('evaluation_reason', '')}"

    return message


def _format_member_with_score(
    member: str,
    member_scores: dict[str, int],
    member_score_sources: dict[str, str],
    default_score: int,
) -> str:
    score = member_scores[member]
    if score != default_score:
        return f"{member}({score})"

    source_label = "등록" if member_score_sources.get(member) == "registered" else "기본"
    return f"{member}({score} · {source_label})"


def render_message(message: dict) -> None:
    if message["role"] == "divider":
        st.divider()
        st.caption(message["content"])
        return

    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message.get("confirmed"):
            st.caption("✅ 확정")
            with st.expander("단톡방 복사용 텍스트"):
                st.code(message["copy_text"], language=None)


def append_and_render(role: str, content: str) -> None:
    """메시지를 기록하고 그 자리에서 바로 그린다.

    기록만 하면 스크립트가 끝까지 실행된 뒤에야 화면에 나타난다. 팀 생성은
    수 초가 걸리므로, 사용자 입력이 먼저 보이도록 즉시 렌더한다.
    """
    message = {"role": role, "content": content}
    st.session_state.messages.append(message)
    render_message(message)
    scroll_to_latest()


def scroll_to_latest() -> None:
    # S1 실측에서 위쪽 생성 버튼을 누른 뒤 자동 추적이 멈췄다.
    # 앱 내부 순번만 HTML에 넣는다. 사용자 문자열은 절대 섞지 않는다.
    st.session_state.scroll_event = st.session_state.get("scroll_event", 0) + 1
    st.html(
        f"<!-- u1-scroll-{st.session_state.scroll_event} -->" + """
        <script>
        (() => {
            const follow = () => {
                const messages = document.querySelectorAll('[data-testid="stChatMessage"]');
                const last = messages[messages.length - 1];
                if (!last) return;
                const bottom = document.querySelector('[data-testid="stBottom"]');
                const inset = bottom ? window.innerHeight - bottom.getBoundingClientRect().top : 140;
                last.style.scrollMarginBottom = `${Math.max(140, inset) + 16}px`;
                last.scrollIntoView({block: "end", behavior: "instant"});
            };
            requestAnimationFrame(() => requestAnimationFrame(follow));
            setTimeout(follow, 150);
            setTimeout(follow, 650);
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


@contextmanager
def conversation_progress(label: str):
    slot = st.empty()
    try:
        with slot.container():
            with st.chat_message("assistant"):
                with st.spinner(label, show_time=True):
                    scroll_to_latest()
                    yield
    finally:
        slot.empty()


def begin_generation() -> None:
    # callback은 입력 렌더 전에 실행된다. 경고/실패 run에도 입력이 펼쳐진다.
    st.session_state.awaiting_approval = False
    st.session_state.confirmed = False
    st.session_state.config = None
    st.session_state.generation_error = None
    st.session_state.feedback_error = None
    st.session_state.failed_feedback = None
    st.session_state.input_warning = None
    st.session_state.model_route = get_default_model_route()


def retry_generation() -> None:
    begin_generation()
    st.session_state.pending_generate = True


def render_team_page() -> None:
    require_auth()

    # 사용자 메시지는 오른쪽, 어시스턴트 메시지는 왼쪽에 배치한다.
    st.markdown(
        """
    <style>
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        flex-direction: row-reverse;
        text-align: right;
        width: fit-content;
        max-width: 80%;
        margin-left: auto;
        background-color: rgba(128, 128, 128, 0.15);
        border-radius: 0.75rem;
        padding: 0.5rem 0.75rem;
    }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) {
        max-width: 80%;
    }
    </style>
    """,
        unsafe_allow_html=True,
    )

    st.title("풋살 팀 편성")

    for key, default in {
        "awaiting_approval": False,
        "config": None,
        "messages": [],
        "generation_error": None,
        "generation_count": 0,
        "feedback_error": None,
        "failed_feedback": None,
        "confirmed": False,
        "input_warning": None,
    }.items():
        if key not in st.session_state:
            st.session_state[key] = default

    has_error = bool(
        st.session_state.generation_error
        or st.session_state.feedback_error
        or st.session_state.input_warning
    )
    with st.expander(
        "팀 구성 입력",
        expanded=has_error or not (st.session_state.awaiting_approval or st.session_state.confirmed),
    ):
        team_request_input = st.text_area(
            "팀 구성 입력",
            placeholder="""팀원: 강병의 김성인 박규원 박종민

분리: 박종민/김성인

묶음: 박규원-박종민""",
            height=320,
            key="team_request_input",
        )
        team_create_button_clicked = st.button("팀 생성", on_click=begin_generation)

    is_retry = st.session_state.pop("pending_generate", False)
    should_generate = team_create_button_clicked or is_retry
    retry_feedback = st.session_state.pop("retry_feedback", False)

    app = get_app(graph_code_stamp(), _model_route())
    fallback_notice = st.session_state.pop("fallback_notice", None)

    # 생성이 시작되기 전에 하단 입력을 그려 고정 스크롤 컨테이너를 유지한다.
    feedback_input = st.chat_input(
        "수정 반영 중입니다" if st.session_state.get("feedback_input") or retry_feedback
        else "예: 김철수와 박영희는 같은 팀으로" if st.session_state.awaiting_approval
        else "팀 생성 후 수정 요청을 입력할 수 있어요",
        key="feedback_input",
        disabled=should_generate or retry_feedback or bool(st.session_state.get("feedback_input"))
        or not st.session_state.awaiting_approval or bool(st.session_state.feedback_error),
    )

    for message in st.session_state.messages:
        render_message(message)

    if st.session_state.pop("scroll_pending", False):
        scroll_to_latest()

    if should_generate:
        if not team_request_input.strip():
            st.session_state.input_warning = "팀원을 입력해주세요."
        else:
            try:
                initial_graph_input = build_graph_input(team_request_input)
                st.session_state.thread_id = str(uuid.uuid4())
                configure_run_logging(st.session_state.thread_id)
                if not is_retry:
                    st.session_state.generation_count += 1
                    if st.session_state.generation_count >= 2:
                        append_and_render("divider", f"🔄 {st.session_state.generation_count}번째 생성")
                    append_and_render("user", team_request_input)
                    st.session_state.team_request = team_request_input

                config = {"configurable": {"thread_id": st.session_state.thread_id}}
                with conversation_progress(fallback_notice or "팀 생성 중 .."):
                    app.invoke(initial_graph_input, config=config)
                    snapshot = app.get_state(config)

                if snapshot.next:
                    st.session_state.awaiting_approval = True
                    st.session_state.config = config
                    st.session_state.displayed_values = deepcopy(snapshot.values)
                    append_and_render("assistant", build_team_message(snapshot.values))
                    st.session_state.scroll_pending = True
                    st.rerun()
            except ValidationError as e:
                st.session_state.input_warning = str(e) + ". 입력을 수정한 후 다시 팀 생성 버튼을 눌러주세요."
            except Exception as e:
                current_route = _model_route()
                next_route = _next_model_route(current_route)
                if next_route:
                    st.session_state.model_route = next_route
                    st.session_state.pending_generate = True
                    st.session_state.fallback_notice = (
                        f"{MODEL_ROUTE_LABELS[current_route]} 호출에 실패해 "
                        f"{MODEL_ROUTE_LABELS[next_route]}로 자동 재시도합니다."
                    )
                    st.rerun()
                st.session_state.generation_error = e

    if st.session_state.input_warning:
        st.warning(st.session_state.input_warning)

    if st.session_state.generation_error is not None:
        st.error("Gemini 3.6 Flash, Gemini 3.5 Flash-Lite, GPT 순차 재시도가 모두 실패했습니다. 잠시 후 다시 시도해주세요.")
        if st.button("다시 시도", on_click=retry_generation):
            st.rerun()
        with st.expander("오류 상세"):
            st.exception(st.session_state.generation_error)

    # AppTest는 disabled 입력도 보낼 수 있으므로 서버에서도 승인 여부·오류를 검사한다.
    processing_feedback = st.session_state.awaiting_approval and (
        retry_feedback or bool(feedback_input) and not st.session_state.feedback_error
    )

    if st.session_state.awaiting_approval and not processing_feedback:
        if st.button("이대로 확정"):
            values = st.session_state.get("displayed_values")
            if not values:
                st.session_state.input_warning = "보관된 팀이 없습니다. 다시 생성해 주세요."
                st.rerun()
            content = build_team_message(values, include_scores=False)
            st.session_state.messages.append({
                "role": "assistant",
                "content": content,
                "confirmed": True,
                "copy_text": content.replace("\n\n- ", "\n").replace("\n- ", "\n"),
            })
            st.session_state.awaiting_approval = False
            st.session_state.confirmed = True
            st.session_state.feedback_error = None
            st.session_state.scroll_pending = True
            st.rerun()

    if processing_feedback:
        feedback = st.session_state.failed_feedback if retry_feedback else feedback_input
        if not retry_feedback:
            append_and_render("user", feedback)
        try:
            configure_run_logging(st.session_state.thread_id)
            with conversation_progress("수정 반영 중 .."):
                snapshot = app.get_state(st.session_state.config)
                if "members_input" not in snapshot.values:
                    original_request = get_original_team_request(st.session_state.messages)
                    if not original_request:
                        raise RuntimeError("기존 팀 구성 입력을 찾을 수 없습니다.")
                    app.invoke(build_graph_input(original_request), config=st.session_state.config)
                    snapshot = app.get_state(st.session_state.config)

                if snapshot.next == ("human_approval",):
                    app.invoke(Command(resume=feedback), config=st.session_state.config)
                elif retry_feedback:
                    # 같은 피드백으로 실패한 노드를 다시 실행한다. 새 resume은 보내지 않는다.
                    app.invoke(None, config=st.session_state.config)
                else:
                    st.session_state.input_warning = "수정 대기 상태가 아닙니다. 팀을 다시 생성해 주세요."
                    st.session_state.awaiting_approval = False
                    st.session_state.scroll_pending = True
                    st.rerun()
                snapshot = app.get_state(st.session_state.config)

            st.session_state.displayed_values = deepcopy(snapshot.values)
            append_and_render("assistant", build_team_message(snapshot.values))
            st.session_state.feedback_error = None
            st.session_state.failed_feedback = None
            st.session_state.scroll_pending = True
            st.rerun()
        except Exception as e:
            st.session_state.feedback_error = e
            st.session_state.failed_feedback = feedback
            st.session_state.scroll_pending = True
            st.rerun()

    if st.session_state.feedback_error is not None:
        st.error("수정 반영 중 오류가 발생했습니다. 같은 요청을 다시 시도하거나 팀을 다시 생성해 주세요.")
        if st.button("다시 시도"):
            st.session_state.retry_feedback = True
            st.rerun()
        with st.expander("오류 상세"):
            st.exception(st.session_state.feedback_error)


st.set_page_config(page_title="풋살 팀 편성", page_icon="⚽")
st.navigation([
    st.Page(render_team_page, title="팀 편성", default=True),
    st.Page("pages/2_점수_관리.py", title="점수 관리", url_path="점수_관리"),
]).run()
