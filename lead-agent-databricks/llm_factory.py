import os, json, yaml, time
from pathlib import Path

_cfg_path = Path(__file__).parent / "model_config.yaml"
with open(_cfg_path) as f:
    CONFIG = yaml.safe_load(f)


class DatabricksLLMAdapter:
    """Calls Databricks Foundation Model APIs via the Databricks SDK.
    Prefers M2M service-principal auth (DATABRICKS_CLIENT_ID/SECRET) so the
    call is not limited by the user-delegated token scopes injected by the
    Apps runtime.  Falls back to DATABRICKS_TOKEN if M2M creds are absent.
    """
    def __init__(self, model, temperature):
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.config import Config
        self.model = model
        self.temperature = temperature
        host          = os.environ["DATABRICKS_HOST"]
        client_id     = os.environ.get("DATABRICKS_CLIENT_ID")
        client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET")
        if client_id and client_secret:
            cfg = Config(host=host, client_id=client_id, client_secret=client_secret)
        else:
            cfg = Config(host=host, token=os.environ["DATABRICKS_TOKEN"])
        self.w = WorkspaceClient(config=cfg)

    def complete(self, system, user):
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
        start = time.time()
        resp = self.w.serving_endpoints.query(
            name=self.model,
            messages=[
                ChatMessage(role=ChatMessageRole.SYSTEM, content=system),
                ChatMessage(role=ChatMessageRole.USER,   content=user),
            ],
            temperature=self.temperature,
        )
        text = resp.choices[0].message.content
        meta = {
            "provider":      "databricks",
            "model":         self.model,
            "latency_ms":    round((time.time() - start) * 1000),
            "input_tokens":  resp.usage.prompt_tokens  if resp.usage else 0,
            "output_tokens": resp.usage.completion_tokens if resp.usage else 0,
        }
        return text, meta


def get_llm(role):
    cfg         = CONFIG["llms"][role]
    provider    = cfg["provider"]
    model       = cfg["model"]
    temperature = cfg.get("temperature", 0.2)
    if provider == "databricks":
        return DatabricksLLMAdapter(model, temperature)
    raise ValueError(f"Unknown provider: {provider}")


def parse_json_response(text):
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    return json.loads(cleaned.strip())