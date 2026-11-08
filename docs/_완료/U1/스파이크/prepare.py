"""착수 전 코드와 S1 단일 변경 사본을 /tmp에 만든다. 레포 앱은 바꾸지 않는다."""
from pathlib import Path
import subprocess

root = Path.cwd()
output = Path('/tmp/u1-spike')
output.mkdir(exist_ok=True)
source = subprocess.check_output(
    ['git', 'show', '6833819:app/main.py'], text=True,
)
source = source.replace(
    'project_root = Path(__file__).resolve().parent.parent',
    f'project_root = Path({str(root)!r})',
)
(output / 'before.py').write_text(source)
source = source.replace(
    '    feedback_input = st.chat_input(\n'
    '        "예: 김철수와 박영희는 같은 팀으로",\n'
    '    )\n',
    '',
)
source = source.replace(
    'if should_generate:\n',
    'feedback_input = st.chat_input(\n'
    '    "예: 김철수와 박영희는 같은 팀으로",\n'
    '    disabled=should_generate or not st.session_state.awaiting_approval,\n'
    ')\n\nif should_generate:\n',
    1,
)
source = source.replace(
    '            msg.empty()\n        except ValidationError',
    '            msg.empty()\n'
    '            if st.session_state.awaiting_approval:\n'
    '                st.rerun()\n'
    '        except ValidationError',
    1,
)
(output / 's1.py').write_text(source)
