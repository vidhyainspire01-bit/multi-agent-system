import os, json
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import delta_store, monitoring
from agents.orchestrator import run_lead_pipeline

app = Flask(__name__, static_folder="frontend", static_url_path="")
CORS(app)

try:
    with app.app_context():
        delta_store.init_delta_tables()
except Exception as _init_err:
    print(f"[Warning] Delta table init deferred: {_init_err}")

@app.route("/")
def index():
    return send_from_directory("frontend", "index.html")

@app.route("/api/leads/process", methods=["POST"])
def process_lead():
    body      = request.get_json()
    raw_input = (body or {}).get("raw_input", "").strip()
    if not raw_input:
        return jsonify({"error": "raw_input required"}), 400

    state = run_lead_pipeline(raw_input)
    if state["status"] == "failed":
        return jsonify({"error": state.get("error", "Pipeline failed")}), 500

    lead_id  = delta_store.save_lead(state)
    total_ms = sum(l.get("latency_ms", 0) for l in state.get("llm_logs", []))
    for log in state.get("llm_logs", []):
        monitoring.log_agent_call(log, lead_id=lead_id)

    score = state.get("score_result") or {}
    route = state.get("routing")      or {}
    nba   = state.get("nba_result")   or {}

    return jsonify({
        "lead_id":             lead_id,
        "status":              state["status"],
        "score_label":         score.get("score_label"),
        "score_value":         score.get("score_value"),
        "confidence":          score.get("confidence"),
        "hot_signals":         score.get("hot_signals", []),
        "queue":               route.get("queue"),
        "priority":            route.get("priority"),
        "sla_hours":           route.get("sla_hours"),
        "primary_action":      nba.get("primary_action"),
        "action_type":         nba.get("action_type"),
        "recommended_package": nba.get("recommended_package"),
        "key_message":         nba.get("key_message"),
        "follow_up_sequence":  nba.get("follow_up_sequence", []),
        "estimated_value_aed": nba.get("estimated_value_aed"),
        "total_latency_ms":    total_ms,
    })

@app.route("/api/leads", methods=["GET"])
def get_leads():
    queue = request.args.get("queue")
    limit = int(request.args.get("limit", 50))
    try:
        return jsonify({"leads": delta_store.get_leads(limit=limit, queue=queue)})
    except Exception as e:
        print(f"[ERROR] get_leads: {e}")
        return jsonify({"leads": [], "error": str(e)}), 200

@app.route("/api/monitoring/stats", methods=["GET"])
def monitoring_stats():
    try:
        return jsonify({"agent_stats": delta_store.get_sentinel_stats()})
    except Exception as e:
        print(f"[ERROR] monitoring_stats: {e}")
        return jsonify({"agent_stats": [], "error": str(e)}), 200

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "app": "rakez-lead-agent"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), debug=False)