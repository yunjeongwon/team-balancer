"""예시 점수·가짜 LLM만 사용하는 N1 브라우저 검증 런처."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path.cwd()))
import dotenv

dotenv.load_dotenv = lambda *args, **kwargs: None
os.environ.pop('GITHUB_TOKEN', None)
os.environ['APP_PASSWORD'] = 'test'

from app.utils import load_scores
from app.schemas.evaluation_schema import EvaluationSchema
from app.schemas.team_schema import TeamSchema
import app.graph.builder as builder
from streamlit.web import bootstrap

port = int(sys.argv[1])
if not 8620 <= port <= 8629:
    raise ValueError('N1 검증 포트는 8620~8629만 사용한다.')

with tempfile.TemporaryDirectory(prefix='n1-scores-') as directory:
    scores_path = Path(directory) / 'scores.json'
    scores_path.write_text(json.dumps({
        'scores': {f'선수{letter}': score for letter, score in zip('ABCDEFGH', [6, 6, 5, 5, 4, 4, 3, 3])},
        'settings': {'default_score': 3, 'max_score': 7},
    }, ensure_ascii=False))
    load_scores._scores_path = lambda: scores_path
    load_scores._get_token = lambda: None

    class Fake:
        def __init__(self, schema=None):
            self.schema = schema

        def with_structured_output(self, schema):
            return Fake(schema)

        def invoke(self, prompt):
            time.sleep(4)
            if self.schema is TeamSchema:
                return TeamSchema(
                    team_a=['선수A', '선수C', '선수E', '선수G'],
                    team_b=['선수B', '선수D', '선수F', '선수H'],
                    score_diff=0, reason='example fake model',
                )
            return EvaluationSchema(status='PASS', reason='example fake evaluation')

    builder.get_model = lambda model_route=None: Fake()
    flags = {'server.port': port, 'server.headless': True, 'browser.gatherUsageStats': False}
    bootstrap.load_config_options(flag_options=flags)
    bootstrap.run('app/main.py', False, [], flags)
