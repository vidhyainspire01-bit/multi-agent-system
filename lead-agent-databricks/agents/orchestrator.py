from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END
from agents.lead_extractor  import extract_lead
from agents.lead_scorer     import score_lead
from agents.router          import route_lead
from agents.nba_recommender import recommend_action
import monitoring

class LeadState(TypedDict):
    raw_input:    str
    lead_data:    Optional[dict]
    score_result: Optional[dict]
    routing:      Optional[dict]
    nba_result:   Optional[dict]
    llm_logs:     list
    error:        Optional[str]
    status:       str

def node_extract(state):
    try:
        lead_data, meta = extract_lead(state["raw_input"])
        monitoring.log_agent_call(meta)
        return {**state, "lead_data": lead_data, "llm_logs": state["llm_logs"]+[meta]}
    except Exception as e:
        return {**state, "error": str(e), "status": "failed"}

def node_score(state):
    if state.get("status") == "failed": return state
    try:
        score_result, meta = score_lead(state["lead_data"])
        monitoring.log_agent_call(meta)
        return {**state, "score_result": score_result, "llm_logs": state["llm_logs"]+[meta]}
    except Exception as e:
        return {**state, "error": str(e), "status": "failed"}

def node_route(state):
    if state.get("status") == "failed": return state
    routing = route_lead(state["score_result"])
    status  = "needs_review" if routing["queue"] == "human_review" else "running"
    return {**state, "routing": routing, "status": status}

def node_nba(state):
    if state.get("status") in ("failed","needs_review"): return state
    try:
        nba_result, meta = recommend_action(state["lead_data"], state["score_result"], state["routing"])
        monitoring.log_agent_call(meta)
        return {**state, "nba_result": nba_result, "status": "completed", "llm_logs": state["llm_logs"]+[meta]}
    except Exception as e:
        return {**state, "error": str(e), "status": "failed"}

def should_continue(state):
    if state["status"] == "failed":       return "end"
    if state["status"] == "needs_review": return "end"
    return "nba"

def build_graph():
    g = StateGraph(LeadState)
    g.add_node("extract", node_extract)
    g.add_node("score",   node_score)
    g.add_node("route",   node_route)
    g.add_node("nba",     node_nba)
    g.set_entry_point("extract")
    g.add_edge("extract", "score")
    g.add_edge("score",   "route")
    g.add_conditional_edges("route", should_continue, {"nba":"nba","end":END})
    g.add_edge("nba", END)
    return g.compile()

GRAPH = build_graph()

def run_lead_pipeline(raw_input):
    return GRAPH.invoke({
        "raw_input": raw_input, "lead_data": None, "score_result": None,
        "routing": None, "nba_result": None, "llm_logs": [],
        "error": None, "status": "running",
    })