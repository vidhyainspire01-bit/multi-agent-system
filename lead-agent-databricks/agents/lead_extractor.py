from llm_factory import get_llm, parse_json_response

SYSTEM = """
You are a RAKEZ lead intake specialist.
Extract structured information from raw lead enquiry text.
Return ONLY valid JSON with these exact fields:
{
  "company_name": string or null,
  "region": string,
  "business_type": string,
  "category": "SME" or "Industrial" or "Unknown",
  "timeline_days": integer or null,
  "visa_count": integer or null,
  "requirements": [list of strings],
  "contact_name": string or null,
  "contact_email": string or null,
  "raw_notes": string
}
Rules: never guess, use null if unsure. Return ONLY JSON, no explanation.
"""

def extract_lead(raw_text):
    llm = get_llm("lead_extractor")
    response, meta = llm.complete(SYSTEM, f"Extract from this enquiry:\n\n{raw_text}")
    lead_data = parse_json_response(response)
    meta["agent"] = "lead_extractor"
    return lead_data, meta