import os, json, time
from datetime import datetime, timezone
from databricks.sdk import WorkspaceClient
from databricks.sdk.config import Config

CATALOG = "sales_agent"
SCHEMA  = "lead_agent"


def _client():
    host = os.environ["DATABRICKS_HOST"]
    cid  = os.environ.get("DATABRICKS_CLIENT_ID")
    csc  = os.environ.get("DATABRICKS_CLIENT_SECRET")
    if cid and csc:
        return WorkspaceClient(config=Config(host=host, client_id=cid, client_secret=csc))
    return WorkspaceClient(config=Config(host=host, token=os.environ["DATABRICKS_TOKEN"]))

def _wh_id():
    return os.environ["DATABRICKS_HTTP_PATH"].rstrip("/").split("/")[-1]

def _run(sql_text):
    w = _client()
    return w.statement_execution.execute_statement(
        warehouse_id=_wh_id(),
        statement=sql_text,
        catalog=CATALOG,
        schema=SCHEMA,
        wait_timeout="30s",
    )

def _rows(res):
    """Return list-of-dict, casting INT/FLOAT columns to Python numbers."""
    if not res.result or not res.result.data_array:
        return []
    INT_T   = {"INT", "BIGINT", "LONG", "SHORT", "BYTE", "INTEGER"}
    FLOAT_T = {"FLOAT", "DOUBLE", "DECIMAL", "REAL"}
    cols = res.manifest.schema.columns
    rows = []
    for row in res.result.data_array:
        d = {}
        for col, val in zip(cols, row):
            # .value extracts the bare string e.g. 'DOUBLE' from ColumnInfoTypeName.DOUBLE
            t = getattr(col.type_name, 'value', str(col.type_name)).upper()
            if val is None:
                d[col.name] = None
            elif t in INT_T:
                try:    d[col.name] = int(val)
                except: d[col.name] = val
            elif t in FLOAT_T:
                try:    d[col.name] = float(val)
                except: d[col.name] = val
            else:
                d[col.name] = val
        rows.append(d)
    return rows


def _esc(val):
    return str(val or "").replace("'", "''")


def init_delta_tables():
    _run(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    _run(f"""
    CREATE TABLE IF NOT EXISTS {CATALOG}.{SCHEMA}.leads (
        id                  BIGINT GENERATED ALWAYS AS IDENTITY,
        created_at          TIMESTAMP,
        raw_input           STRING,
        company_name        STRING,
        region              STRING,
        business_type       STRING,
        category            STRING,
        timeline_days       INT,
        visa_count          INT,
        requirements        STRING,
        contact_name        STRING,
        contact_email       STRING,
        score_label         STRING,
        score_value         INT,
        score_confidence    DOUBLE,
        score_reasoning     STRING,
        queue               STRING,
        priority            STRING,
        sla_hours           INT,
        agent_tier          STRING,
        primary_action      STRING,
        action_type         STRING,
        recommended_package STRING,
        key_message         STRING,
        follow_up_sequence  STRING,
        estimated_value_aed INT,
        status              STRING
    ) USING DELTA
    """)
    _run(f"""
    CREATE TABLE IF NOT EXISTS {CATALOG}.{SCHEMA}.sentinel_logs (
        id            BIGINT GENERATED ALWAYS AS IDENTITY,
        logged_at     TIMESTAMP,
        lead_id       BIGINT,
        agent         STRING,
        provider      STRING,
        model         STRING,
        latency_ms    INT,
        input_tokens  INT,
        output_tokens INT,
        cost_usd      DOUBLE
    ) USING DELTA
    """)
    print(f"[Delta] Tables ready in {CATALOG}.{SCHEMA}")


def save_lead(state):
    lead  = state.get("lead_data")    or {}
    score = state.get("score_result") or {}
    route = state.get("routing")      or {}
    nba   = state.get("nba_result")   or {}
    _run(f"""
        INSERT INTO {CATALOG}.{SCHEMA}.leads (
            created_at, raw_input, company_name, region, business_type, category,
            timeline_days, visa_count, requirements, contact_name, contact_email,
            score_label, score_value, score_confidence, score_reasoning,
            queue, priority, sla_hours, agent_tier,
            primary_action, action_type, recommended_package, key_message,
            follow_up_sequence, estimated_value_aed, status
        ) VALUES (
            '{datetime.now(timezone.utc).isoformat()}',
            '{_esc(state.get("raw_input",""))}',
            '{_esc(lead.get("company_name"))}',
            '{_esc(lead.get("region"))}',
            '{_esc(lead.get("business_type"))}',
            '{_esc(lead.get("category"))}',
            {lead.get("timeline_days") or "NULL"},
            {lead.get("visa_count") or "NULL"},
            '{_esc(json.dumps(lead.get("requirements", [])))}',
            '{_esc(lead.get("contact_name"))}',
            '{_esc(lead.get("contact_email"))}',
            '{score.get("score_label","")}',
            {score.get("score_value") or "NULL"},
            {score.get("confidence") or "NULL"},
            '{_esc(score.get("reasoning",""))}',
            '{route.get("queue","")}',
            '{route.get("priority","")}',
            {route.get("sla_hours") or "NULL"},
            '{route.get("agent_tier") or ""}',
            '{_esc(nba.get("primary_action",""))}',
            '{nba.get("action_type","")}',
            '{_esc(nba.get("recommended_package",""))}',
            '{_esc(nba.get("key_message",""))}',
            '{_esc(json.dumps(nba.get("follow_up_sequence", [])))}',
            {nba.get("estimated_value_aed") or "NULL"},
            '{state.get("status","completed")}'
        )
    """)
    res = _run(f"SELECT MAX(id) AS lead_id FROM {CATALOG}.{SCHEMA}.leads")
    rows = _rows(res)
    return int(rows[0]["lead_id"]) if rows and rows[0]["lead_id"] else 0


def get_leads(limit=50, queue=None):
    if queue:
        sql_text = f"SELECT * FROM {CATALOG}.{SCHEMA}.leads WHERE queue='{queue}' ORDER BY created_at DESC LIMIT {limit}"
    else:
        sql_text = f"SELECT * FROM {CATALOG}.{SCHEMA}.leads ORDER BY created_at DESC LIMIT {limit}"
    return _rows(_run(sql_text))


def get_sentinel_stats():
    return _rows(_run(f"""
        SELECT agent, COUNT(*) AS calls,
               ROUND(AVG(latency_ms),0) AS avg_latency_ms,
               ROUND(SUM(cost_usd),4)   AS total_cost_usd,
               SUM(input_tokens+output_tokens) AS total_tokens
        FROM {CATALOG}.{SCHEMA}.sentinel_logs
        GROUP BY agent ORDER BY calls DESC
    """))