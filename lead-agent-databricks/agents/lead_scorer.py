from llm_factory import get_llm, parse_json_response

SYSTEM = """
You are the RAKEZ Lead Scoring Engine.
Score leads as Hot / Warm / Cold using these rules:

HOT (75-100): timeline <= 30 days, Europe/US region, IT/FinTech/Consulting, SME 1-5 visas, specific package mentioned.
WARM (45-74): 31-90 days, Middle East/South Asia, Trading/Retail/Services.
COLD (0-44): >90 days or unknown timeline, vague requirements, Industrial, high visa count.

Return ONLY valid JSON:
{
  "score_label": "Hot" or "Warm" or "Cold",
  "score_value": integer 0-100,
  "confidence": float 0.0-1.0,
  "hot_signals": [list of strings],
  "risk_signals": [list of strings],
  "reasoning": "1-2 sentences"
}
"""

def score_lead(lead_data):
    llm = get_llm("lead_scorer")
    response, meta = llm.complete(SYSTEM, f"Score this RAKEZ lead:\n\n{lead_data}")
    score_result = parse_json_response(response)
    meta["agent"] = "lead_scorer"
    return score_result, meta