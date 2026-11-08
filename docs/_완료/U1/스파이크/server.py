import os, sys, time
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import dotenv
dotenv.load_dotenv=lambda *a,**k:None
os.environ.pop('GITHUB_TOKEN',None)
os.environ['APP_PASSWORD']='test'
from app.utils import load_scores
load_scores._scores_path=lambda:Path.cwd()/'data/scores.json'
load_scores._get_token=lambda:None
import app.graph.builder as builder
from app.schemas.evaluation_schema import EvaluationSchema
from app.schemas.team_schema import TeamSchema
class Fake:
    def __init__(self,schema=None):self.schema=schema
    def with_structured_output(self,schema):return Fake(schema)
    def invoke(self,prompt):
        time.sleep(4)
        if self.schema is TeamSchema:
            return TeamSchema(team_a=['a','c','e','g'],team_b=['b','d','f','h'],score_diff=0,reason='fake')
        return EvaluationSchema(status='PASS',reason='fake')
builder.get_model=lambda model_route=None:Fake()
from streamlit.web import bootstrap
bootstrap.load_config_options(flag_options={'server.port':int(sys.argv[2]),'server.headless':True,'browser.gatherUsageStats':False})
bootstrap.run(sys.argv[1],False,[],{'server.port':int(sys.argv[2]),'server.headless':True,'browser.gatherUsageStats':False})
