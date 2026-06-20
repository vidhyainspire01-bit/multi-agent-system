import os
from datetime import datetime, timezone
from databricks.sdk import WorkspaceClient
from databricks.sdk.config import Config

CATALOG = "sales_agent"
SCHEMA  = "lead_agent"

COST_TABLE = {
    ("azure_openai", "gpt-4o"):      {"input": 0.005,   "output": 0.015},
    ("azure_openai", "gpt-4o-mini"): {"input": 0.00015, "output": 0.0006},
}

def _calc_cost(provider, model, inp, out):
    rates = COST_TABLE.get((provider, model), {"input": 0.001, "output": 0.002})
    return round((inp/1000)*rates["input"] + (out/1000)*rates["output"], 6)

def _client():
    host = os.environ["DATABRICKS_HOST"]
    cid  = os.environ.get("DATABRICKS_CLIENT_ID")
    csc  = os.environ.get("DATABRICKS_CLIENT_SECRET")
    if cid and csc:
        return WorkspaceClient(config=Config(host=host, client_id=cid, client_secret=csc))
    return WorkspaceClient(config=Config(host=host, token=os.environ["DATABRICKS_TOKEN"]))

def _wh_id():
    return os.environ["DATABRICKS_HTTP_PATH"].rstrip("/").split("/")[-1]

def log_agent_call(meta, lead_id=None):
    cost = _calc_cost(
        meta.get("provider",""), meta.get("model",""),
        meta.get("input_tokens",0), meta.get("output_tokens",0),
    )
    try:
        w = _client()
        w.statement_execution.execute_statement(
            warehouse_id=_wh_id(),
            statement=f"""
                INSERT INTO {CATALOG}.{SCHEMA}.sentinel_logs
                  (logged_at, lead_id, agent, provider, model,
                   latency_ms, input_tokens, output_tokens, cost_usd)
                VALUES (
                  '{datetime.now(timezone.utc).isoformat()}',
                  {lead_id or "NULL"},
                  '{meta.get("agent","")}',
                  '{meta.get("provider","")}',
                  '{meta.get("model","")}',
                  {meta.get("latency_ms",0)},
                  {meta.get("input_tokens",0)},
                  {meta.get("output_tokens",0)},
                  {cost}
                )
            """,
            catalog=CATALOG, schema=SCHEMA, wait_timeout="10s",
        )
    except Exception as e:
        print(f"[Sentinel] Warning: {e}")