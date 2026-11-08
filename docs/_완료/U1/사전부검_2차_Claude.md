# U1 사전 부검 2차 (Claude · 읽기 전용 · master dc64f00) — 막힘 1

막힘: U7 보관값 갱신 시점 누락 → 수정 뒤 확정하면 수정 전 팀 확정(main.py:298 · :376-386 · test_main_app.py:131-150).
주의: 확정 뒤 resume(격리 실험: None→UnboundLocalError, "확정"→LLM 재호출, ""→수정 실패 상태면 LLM 재호출) ·
수정 실패 뒤 다음 수정 무시(main.py:368-371 · :380-383, 격리 확인) · 체크포인트 유실 복구가 다른 팀에 수정 적용(:357-366) ·
text_area key=team_request 충돌로 거짓 폴백(:276 · :305-317, 격리 확인) · L1 뒤 ValidationError 증가와 접힘 조건 ·
spinner 빈 말풍선(chat.py:417, AppTest 확인).
참고: 성공 뒤 st.rerun 이중 실행 없음(RerunException 은 BaseException) · thread_id 규칙 · 보관은 snapshot.values 통째 ·
공석 0점과 화면 표시 충돌 없음 · U1 워크트리는 3cb4c68 이라 U7 없음.
모름: expander expanded True→False 실제 접힘 · 빈 말풍선 실화면 · 처리 중 이전 run 의 확정 버튼 클릭 순서 · 통합 pytest.
격리 실험 위치: /private/tmp/claude-501/-Users-jw-hyperwise-n8n-workspace/127aaf24-e75b-40e8-9fc5-ad52bc9cc590/scratchpad/pm2/
