from app.graph.nodes.human_approval_node import human_approval_node
from app.graph.nodes.input_node import input_node
from app.graph.nodes.score_fetch_node import score_fetch_node
from app.graph.nodes.team_generator_node import team_generator_node
from app.graph.state import TeamState
from langgraph.graph import START, StateGraph, END
from app.llm.model import get_model
from app.schemas.constraint_schema import RequestConstraints
from langgraph.checkpoint.memory import InMemorySaver

def graph_builder():
    builder = StateGraph(TeamState)

    request_llm = get_model(RequestConstraints)

    builder.add_node("input", input_node)
    builder.add_node("score_fetch", score_fetch_node)
    builder.add_node("team_generator", lambda state: team_generator_node(state, request_llm))
    builder.add_node("human_approval", human_approval_node)

    builder.add_edge(START, "input")
    builder.add_edge("input", "score_fetch")
    builder.add_edge("score_fetch", "team_generator")
    builder.add_edge("team_generator", "human_approval")

    def human_approval_continue(state: TeamState):
        if state["feedback"]:
            return "team_generator"
        
        return END

    builder.add_conditional_edges(
        "human_approval",
        human_approval_continue,
        ["team_generator", END]
    )

    app = builder.compile(checkpointer=InMemorySaver())

    return app
