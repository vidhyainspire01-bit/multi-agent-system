import yaml
from pathlib import Path

with open(Path(__file__).parent.parent / "model_config.yaml") as f:
    _cfg = yaml.safe_load(f)
THRESHOLD = _cfg["guardrails"]["min_confidence_for_auto_route"]

def route_lead(score_result):
    label      = score_result["score_label"]
    confidence = score_result["confidence"]
    value      = score_result["score_value"]

    if confidence < THRESHOLD:
        return {"queue":"human_review","priority":"normal","reason":f"Confidence {confidence:.0%} below threshold","sla_hours":4,"agent_tier":None}
    if label == "Hot":
        return {"queue":"hot_leads","priority":"urgent","reason":f"Hot lead score {value}","sla_hours":1,"agent_tier":"senior"}
    elif label == "Warm":
        return {"queue":"nurture","priority":"normal","reason":f"Warm lead score {value}","sla_hours":24,"agent_tier":"standard"}
    else:
        return {"queue":"cold_nurture","priority":"low","reason":f"Cold lead score {value}","sla_hours":72,"agent_tier":"standard"}