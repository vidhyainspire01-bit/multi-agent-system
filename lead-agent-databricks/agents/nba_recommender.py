from llm_factory import get_llm, parse_json_response

SYSTEM = """
You are the RAKEZ Next Best Action (NBA) advisor.
Recommend the most effective action for the sales team.

RAKEZ context:
- Free zone in Ras Al Khaimah, UAE
- Packages: Flexi Desk (Starter/Growth), Office Space, Warehouse, Industrial Land
- Services: Trade License, Visa, PRO services, VAS
- Hot leads: respond within 1 hour, virtual meeting, fast track

Return ONLY valid JSON:
{
  "primary_action": string,
  "action_type": "outreach" or "meeting" or "offer" or "escalate",
  "recommended_package": string or null,
  "key_message": "1 sentence for the sales agent",
  "follow_up_sequence": [
    {"day": 1, "action": string},
    {"day": 3, "action": string},
    {"day": 7, "action": string}
  ],
  "estimated_value_aed": integer or null,
  "confidence": float,
  "reasoning": string
}
"""

def recommend_action(lead_data, score_result, routing, context_type="new_lead"):
    llm = get_llm("nba_recommender")
    user_prompt = f"""
Context: {context_type}
Lead: {lead_data}
Score: {score_result}
Routing: {routing}
What is the best next action for the RAKEZ sales team?
"""
    response, meta = llm.complete(SYSTEM, user_prompt)
    nba_result = parse_json_response(response)
    meta["agent"] = "nba_recommender"
    return nba_result, meta