"""Sales follow-up loop: AI SDR drafts, AE approves, post-call recaps."""

from .brand import BrandBrain
from .crm import CRM, Contact
from .eventbus import EventBus
from .llm import LLM


EMAIL_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["subject", "body"],
    "additionalProperties": False,
}

BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "company_summary": {"type": "string"},
        "likely_pains": {"type": "array", "items": {"type": "string"}},
        "talk_track": {"type": "array", "items": {"type": "string"}},
        "objection_responses": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "objection": {"type": "string"},
                    "response": {"type": "string"},
                },
                "required": ["objection", "response"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["company_summary", "likely_pains", "talk_track", "objection_responses"],
    "additionalProperties": False,
}

NOTES_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "next_steps": {"type": "array", "items": {"type": "string"}},
        "decision_makers": {"type": "array", "items": {"type": "string"}},
        "stage": {"type": "string", "enum": ["demo", "proposal", "won", "lost"]},
    },
    "required": ["summary", "next_steps", "decision_makers", "stage"],
    "additionalProperties": False,
}


def ai_sdr_draft(llm: LLM, brand: BrandBrain, contact: Contact, signal: dict) -> dict:
    """Draft an SDR outreach email referencing the triggering signal."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system=(
            "You are an AI SDR. Write a first-touch outreach that references the specific "
            "signal that qualified this lead. Conversational, no jargon, one ask."
        ),
        user=(
            f"Lead: {contact.name}, {contact.title} at {contact.company} ({contact.industry})\n"
            f"Score: {contact.score} (fit {contact.fit_score} / intent {contact.intent_score})\n"
            f"Triggering signal: {signal['type']} — {signal.get('detail', '')}\n\n"
            "Draft a 70-100 word email. End with a 15-min meeting ask."
        ),
        json_schema=EMAIL_SCHEMA,
        max_tokens=2000,
    )
    return response.parsed


def call_brief(llm: LLM, brand: BrandBrain, contact: Contact) -> dict:
    """Pre-meeting brief for the AE."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You prep AEs for discovery calls. Concise, actionable, no fluff.",
        user=(
            f"Build a pre-call brief for {contact.name}, {contact.title} at "
            f"{contact.company} ({contact.industry}, {contact.company_size}).\n"
            f"Recent activity: {[h['action'] for h in contact.history[-5:]]}"
        ),
        json_schema=BRIEF_SCHEMA,
        thinking=True,
        max_tokens=4000,
    )
    return response.parsed


def extract_call_notes(llm: LLM, transcript: str) -> dict:
    """Take a Gong/Fathom transcript and extract structured next steps."""
    response = llm.call(
        system="Extract call notes. Be concrete. Pull verbatim phrases for next steps.",
        user=f"Transcript:\n\n{transcript}\n\nExtract structured notes.",
        json_schema=NOTES_SCHEMA,
        max_tokens=4000,
    )
    return response.parsed


def compose_recap(
    llm: LLM, brand: BrandBrain, contact: Contact, notes: dict
) -> dict:
    """Post-call recap email for AE 1-click send."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="Write the post-call recap from the AE's voice. Warm, concrete, actionable.",
        user=(
            f"Recipient: {contact.name} at {contact.company}\n"
            f"Call summary: {notes['summary']}\n"
            f"Agreed next steps: {notes['next_steps']}\n\n"
            "Write the recap email. Restate next steps with owners and dates. 100-150 words."
        ),
        json_schema=EMAIL_SCHEMA,
        max_tokens=2000,
    )
    return response.parsed


def run_sales_handoff(
    llm: LLM,
    brand: BrandBrain,
    crm: CRM,
    eventbus: EventBus,
    email: str,
    signal: dict,
) -> dict:
    """Triggered by lead.qualified_for_sales: draft outreach + brief, queue AE approval."""
    contact = crm.contacts[email]
    outreach = ai_sdr_draft(llm, brand, contact, signal)
    brief = call_brief(llm, brand, contact)
    crm.upsert_deal(email, stage="demo")
    crm.log(email, "sdr_drafted", outreach["subject"])

    package = {"email": email, "outreach": outreach, "brief": brief}
    eventbus.publish("ae.approval_required", package)
    return package


def run_post_call(
    llm: LLM,
    brand: BrandBrain,
    crm: CRM,
    eventbus: EventBus,
    email: str,
    transcript: str,
) -> dict:
    """Triggered by call.ended webhook: extract notes, draft recap."""
    contact = crm.contacts[email]
    notes = extract_call_notes(llm, transcript)
    recap = compose_recap(llm, brand, contact, notes)
    crm.upsert_deal(email, stage=notes["stage"])
    crm.log(email, "call_notes", notes["summary"])

    package = {"email": email, "notes": notes, "recap": recap}
    eventbus.publish("ae.recap_ready", package)
    return package
