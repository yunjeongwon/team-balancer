import streamlit as st
from streamlit.testing.v1 import AppTest

import app.graph.builder as builder_mod
import app.graph.nodes.score_fetch_node as score_fetch_mod
from app.constants import PLACEHOLDER_MEMBER
from app.schemas.evaluation_schema import EvaluationSchema
from app.schemas.team_schema import TeamSchema


def _app():
    """require_auth() 가 st.stop() 으로 본문 렌더를 막으므로 인증된 상태로 시작한다."""
    at = AppTest.from_file("app/main.py")
    at.session_state["authenticated"] = True
    at.run()
    return at


def _generate(at, members_text):
    at.text_area[0].input(
        f"""
팀원:
{members_text}
"""
    ).run()
    at.button[0].click().run()


def _generate_structured(at, request_text):
    at.text_area[0].input(request_text).run()
    at.button[0].click().run()


def test_each_new_generation_gets_a_fresh_thread_id(fake_llm):
    at = _app()

    _generate(at, "a b")
    thread_1 = at.session_state["thread_id"]

    _generate(at, "c d e f")
    thread_2 = at.session_state["thread_id"]

    assert thread_1 != thread_2


def test_structured_textarea_request_reaches_graph(fake_llm):
    at = _app()

    _generate_structured(
        at,
        """
팀원:
a
b
c
d

묶음:
a-b

분리:
a/c
""",
    )

    assert at.session_state["awaiting_approval"] is True


def test_empty_placeholder_member_is_not_shown_to_the_user(fake_llm):
    fake_llm.team_responses = [
        TeamSchema(team_a=["a", PLACEHOLDER_MEMBER], team_b=["b", "c"], score_diff=0, reason="fake")
    ]

    at = _app()
    _generate(at, "a b c")

    rendered = at.chat_message[-1].markdown[0].value
    assert PLACEHOLDER_MEMBER not in rendered


def test_generated_result_shows_member_scores_and_team_totals(fake_llm):
    at = _app()
    _generate(at, "a b")

    rendered = at.chat_message[-1].markdown[0].value
    assert "🔵 블루팀 (총점: 3)" in rendered
    assert "🟡 골드팀 (총점: 3)" in rendered
    assert "a(3 · 기본)" in rendered
    assert "b(3 · 기본)" in rendered
    assert "3점" not in rendered


def test_generated_result_distinguishes_registered_and_default_scores(fake_llm, monkeypatch):
    monkeypatch.setattr(score_fetch_mod, "load_scores", lambda: {"a": 3})

    at = _app()
    _generate(at, "a b")

    rendered = at.chat_message[-1].markdown[0].value
    assert "a(3 · 등록)" in rendered
    assert "b(3 · 기본)" in rendered


def test_generated_result_marks_score_source_only_at_default_score(fake_llm, monkeypatch):
    monkeypatch.setattr(score_fetch_mod, "load_scores", lambda: {"a": 3, "b": 5, "c": 4, "d": 4})

    at = _app()
    _generate(at, "a b c d")

    rendered = at.chat_message[-1].markdown[0].value
    assert "a(3 · 등록)" in rendered
    assert "b(5)" in rendered
    assert "b(5 ·" not in rendered


def test_generated_result_handles_legacy_state_without_score_sources(fake_llm, monkeypatch):
    original_score_fetch_node = builder_mod.score_fetch_node

    def legacy_score_fetch_node(state):
        result = original_score_fetch_node(state)
        result.pop("member_score_sources")
        return result

    monkeypatch.setattr(builder_mod, "score_fetch_node", legacy_score_fetch_node)

    at = _app()
    _generate(at, "a b")

    rendered = at.chat_message[-1].markdown[0].value
    assert "a(3 · 기본)" in rendered
    assert "b(3 · 기본)" in rendered


def test_confirm_adds_scoreless_result_without_changing_previous_message(fake_llm):
    at = _app()
    _generate(at, "a b")

    scored_result = at.chat_message[-1].markdown[0].value

    at.button[1].click().run()

    assert at.chat_message[-2].markdown[0].value == scored_result
    assert "총점: 3" in at.chat_message[-2].markdown[0].value
    assert "a(3 · 기본)" in at.chat_message[-2].markdown[0].value

    rendered = at.chat_message[-1].markdown[0].value
    assert "총점" not in rendered
    assert "(3)" not in rendered
    assert "🔵 블루팀" in rendered
    assert "🟡 골드팀" in rendered


def test_invalid_feedback_result_is_replaced_before_display(fake_llm):
    fake_llm.team_responses = [
        TeamSchema(team_a=["a"], team_b=["b", "c", "d"], score_diff=0, reason="invalid")
    ]

    at = _app()
    _generate(at, "a b c d")

    at.chat_input[0].set_value("다시 섞어줘").run()

    rendered = at.chat_message[-1].markdown[0].value
    assert "검증 실패" not in rendered
    assert "🔵 블루팀 (총점: 6)" in rendered
    assert "🟡 골드팀 (총점: 6)" in rendered
    for member in "abcd":
        assert f"{member}(3 · 기본)" in rendered


def test_feedback_reaches_the_prompt_as_plain_text_not_a_dict(fake_llm):
    at = _app()
    _generate(at, "a b")

    at.chat_input[0].set_value("a와 b는 같은 팀으로").run()

    retry_prompt_text = fake_llm.team_prompts[-1][-1].content
    assert "a와 b는 같은 팀으로" in retry_prompt_text
    assert "{'feedback'" not in retry_prompt_text


def test_feedback_recovers_when_graph_cache_loses_its_checkpoint(fake_llm):
    at = _app()
    _generate(at, "a b")

    # 배포 갱신 등으로 캐시된 그래프가 교체되면 InMemorySaver의 체크포인트는
    # 사라져도 Streamlit 세션 상태는 남아 있을 수 있다.
    st.cache_resource.clear()

    at.chat_input[0].set_value("a와 b는 같은 팀으로").run()

    assert at.session_state["awaiting_approval"] is True
    retry_prompt_text = fake_llm.team_prompts[-1][-1].content
    assert "a와 b는 같은 팀으로" in retry_prompt_text


class _FallbackFakeLLM:
    """지정한 경로에서만 실패하는 모델 stub."""

    def __init__(self, model_route, failed_routes):
        self.model_route = model_route
        self.failed_routes = failed_routes

    def with_structured_output(self, schema):
        return self

    def invoke(self, prompt):
        if self.model_route in self.failed_routes:
            raise RuntimeError(f"simulated {self.model_route} failure")
        return EvaluationSchema(status="PASS", reason="gpt ok")


def _app_with_fallbacks(monkeypatch, failed_routes):
    st.cache_resource.clear()
    monkeypatch.delenv("USE_GPT", raising=False)
    monkeypatch.setattr(
        builder_mod,
        "get_model",
        lambda model_route=None: _FallbackFakeLLM(model_route, failed_routes),
    )

    at = AppTest.from_file("app/main.py")
    at.session_state["authenticated"] = True
    at.run()
    return at


def test_gemini_failure_falls_back_to_gemini_lite(monkeypatch):
    at = _app_with_fallbacks(monkeypatch, {"gemini"})

    _generate_structured(at, "팀원:\na\nb\nc\nd\n")

    assert at.session_state["model_route"] == "gemini_lite"
    assert at.session_state["awaiting_approval"] is True


def test_both_gemini_failures_fall_back_to_gpt(monkeypatch):
    at = _app_with_fallbacks(monkeypatch, {"gemini", "gemini_lite"})

    _generate_structured(at, "팀원:\na\nb\nc\nd\n")

    assert at.session_state["model_route"] == "gpt"
    assert at.session_state["awaiting_approval"] is True
    assert "GPT로 전환하고 재시도" not in [b.label for b in at.button]


def test_shows_error_only_after_gpt_fallback_also_fails(monkeypatch):
    at = _app_with_fallbacks(monkeypatch, {"gemini", "gemini_lite", "gpt"})

    _generate_structured(at, "팀원:\na\nb\nc\nd\n")

    assert at.session_state["model_route"] == "gpt"
    assert at.session_state["awaiting_approval"] is False
    assert any("순차 재시도가 모두 실패했습니다" in error.value for error in at.error)


def test_apptest_main_does_not_reinject_github_token(fake_llm):
    """회귀 방지: main.py 의 런타임 load_dotenv() 가 .env 의 GITHUB_TOKEN 을 다시 주입해
    테스트가 실제 GitHub 백엔드(프로덕션 scores-data 브랜치)로 빠지지 않아야 한다.
    isolate_github_token 픽스처가 load_dotenv 를 무력화하므로, main.py 실행 후에도
    _get_token() 은 None 이어야 한다."""
    from app.utils import load_scores as ls

    at = _app()

    assert ls._get_token() is None


def test_confirm_after_revision_and_cache_clear_uses_last_displayed_result(fake_llm, monkeypatch):
    from langgraph.graph.state import CompiledStateGraph
    import random

    monkeypatch.setattr(random, 'choice', lambda results: next(
        r for r in results if set(r.team_a) == {'a', 'b'}
    ))
    fake_llm.team_responses = [
        TeamSchema(team_a=['a', 'c'], team_b=['b', 'd'], score_diff=0, reason='revised')
    ]
    at = _app()
    _generate(at, 'a b c d')
    assert set(at.session_state['displayed_values']['team_a']) == {'a', 'b'}
    at.chat_input[0].set_value('a와 c를 같은 팀으로').run()
    last_values = dict(at.session_state['displayed_values'])
    assert last_values['team_a'] == ['a', 'c']
    st.cache_resource.clear()

    def forbidden(*args, **kwargs):
        raise AssertionError('확정은 그래프를 읽거나 실행하지 않는다')

    monkeypatch.setattr(CompiledStateGraph, 'get_state', forbidden)
    monkeypatch.setattr(CompiledStateGraph, 'invoke', forbidden)
    at.button[1].click().run()
    assert not at.exception
    assert at.session_state['awaiting_approval'] is False
    assert at.chat_message[-1].markdown[0].value == '🔵 블루팀\n\n- a\n- c\n\n🟡 골드팀\n\n- b\n- d'
    assert at.code[0].value == '🔵 블루팀\na\nc\n\n🟡 골드팀\nb\nd'


def test_chat_input_is_present_disabled_before_generation_and_after_confirm(fake_llm):
    at = _app()
    assert at.chat_input[0].disabled
    _generate(at, 'a b')
    assert not at.chat_input[0].disabled
    at.button[1].click().run()
    assert at.chat_input[0].disabled
    assert any(c.value == '✅ 확정' for c in at.caption)
    # AppTest는 disabled에서도 값을 보낸다. 서버의 승인 조건이 차단해야 한다.
    before = list(at.session_state['messages'])
    at.chat_input[0].set_value('반영하면 안 됨').run()
    assert at.session_state['messages'] == before


def test_feedback_is_rendered_and_confirm_is_absent_while_model_runs(fake_llm, monkeypatch):
    at = _app()
    _generate(at, 'a b')
    rendered, buttons = [], []
    original_markdown, original_button = st.markdown, st.button

    def markdown(body, *args, **kwargs):
        rendered.append(body)
        return original_markdown(body, *args, **kwargs)

    def button(label, *args, **kwargs):
        buttons.append(label)
        return original_button(label, *args, **kwargs)

    monkeypatch.setattr(st, 'markdown', markdown)
    monkeypatch.setattr(st, 'button', button)
    original = fake_llm.with_structured_output

    def structured(schema):
        bound = original(schema)
        invoke = bound.invoke
        def observe(prompt):
            assert '다시 섞어줘' in rendered
            assert '이대로 확정' not in buttons
            return invoke(prompt)
        bound.invoke = observe
        return bound

    # 캐시를 비워 관측 모델을 바인딩한다. 기존 체크포인트 복구도 함께 거친다.
    monkeypatch.setattr(fake_llm, 'with_structured_output', structured)
    st.cache_resource.clear()
    at.chat_input[0].set_value('다시 섞어줘').run()
    assert not at.error
    assert not at.exception


def test_input_collapses_only_after_success_and_opens_on_empty_generation(fake_llm):
    at = _app()
    assert at.expander[0].proto.expanded
    _generate(at, 'a b')
    assert not at.expander[0].proto.expanded
    assert 'a b' in at.text_area[0].value
    at.text_area[0].input('').run()
    at.button[0].click().run()
    assert at.warning
    assert at.expander[0].proto.expanded


def test_confirm_without_displayed_snapshot_requests_regeneration(fake_llm):
    at = _app()
    _generate(at, 'a b')
    del at.session_state['displayed_values']
    before = len(at.session_state['messages'])
    at.button[1].click().run()
    assert len(at.session_state['messages']) == before
    assert any('다시 생성' in w.value for w in at.warning)


def test_revision_retry_keeps_displayed_snapshot_and_blocks_new_feedback(fake_llm, monkeypatch):
    at = _app()
    _generate(at, 'a b')
    saved = dict(at.session_state['displayed_values'])
    # 기존 그래프에 바인딩된 응답 목록을 비워 LLM invoke에서 실패하게 한다.
    fake_llm.team_responses.clear()
    at.chat_input[0].set_value('같은 요청 재시도').run()
    assert at.error
    assert at.expander[0].proto.expanded
    assert at.session_state['displayed_values'] == saved
    assert at.chat_input[0].disabled
    assert at.exception  # 상세 오류는 접힌 expander 안에 남는다.
    count = len(fake_llm.team_prompts)
    at.chat_input[0].set_value('새 피드백 차단').run()
    assert len(fake_llm.team_prompts) == count
    fake_llm.team_responses.append(TeamSchema(team_a=['a'], team_b=['b'],score_diff=0,reason='retry'))
    next(b for b in at.button if b.label == '다시 시도').click().run()
    assert not at.error
    assert not at.exception
    assert at.session_state['awaiting_approval']
    assert '같은 요청 재시도' in fake_llm.team_prompts[-1][-1].content
    assert sum(m['content'] == '같은 요청 재시도' for m in at.session_state['messages']) == 1


def test_terminal_generation_failure_can_retry_and_keeps_input_open(monkeypatch):
    failed_routes = {'gemini', 'gemini_lite', 'gpt'}
    at = _app_with_fallbacks(monkeypatch, failed_routes)
    _generate(at, 'a b')
    assert at.expander[0].proto.expanded
    assert not at.expander[-1].proto.expanded
    failed_routes.clear()
    next(b for b in at.button if b.label == '다시 시도').click().run()
    assert not at.error
    assert at.session_state['awaiting_approval']


def test_members_are_listed_on_separate_lines(fake_llm):
    at = _app()
    _generate(at, 'a b c d')
    rendered = at.chat_message[-1].markdown[0].value
    for name in 'abcd':
        assert f'\n- {name}(3 · 기본)' in rendered


def test_new_feedback_outside_approval_requires_regeneration_without_retry(fake_llm, monkeypatch):
    from langgraph.graph.state import CompiledStateGraph

    at = _app()
    _generate(at, 'a b')
    saved = dict(at.session_state['displayed_values'])
    original_get_state = CompiledStateGraph.get_state

    def no_approval(self, *args, **kwargs):
        return original_get_state(self, *args, **kwargs)._replace(next=('team_generator',))

    monkeypatch.setattr(CompiledStateGraph, 'get_state', no_approval)
    count = len(fake_llm.team_prompts)
    at.chat_input[0].set_value('새 요청').run()
    assert any('다시 생성' in w.value for w in at.warning)
    assert not any(b.label == '다시 시도' for b in at.button)
    assert at.chat_input[0].disabled
    assert at.session_state['displayed_values'] == saved
    assert len(fake_llm.team_prompts) == count


def test_navigation_names_pages_without_rerunning_the_entrypoint(fake_llm, monkeypatch):
    observed_pages = []
    navigate = st.navigation

    def observe_navigation(pages, *args, **kwargs):
        observed_pages.append([(page.title, page.url_path) for page in pages])
        return navigate(pages, *args, **kwargs)

    monkeypatch.setattr(st, "navigation", observe_navigation)
    at = _app()

    assert observed_pages == [[("팀 편성", ""), ("점수 관리", "점수_관리")]]
    assert not at.exception
    assert len(at.text_area) == 1
    assert [button.label for button in at.button] == ["팀 생성"]
