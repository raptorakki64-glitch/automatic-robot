"""Nurture loop: enrich → score → segment → personalize → route."""

from .brand import BrandBrain
from .crm import CRM, Contact
from .eventbus import EventBus
from .llm import LLM


SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "fit_score": {"type": "integer", "minimum": 0, "maximum": 50},
        "intent_score": {"type": "integer", "minimum": 0, "maximum": 50},
        "stage": {"type": "string", "enum": ["lead", "mql", "sql"]},
        "reasoning": {"type": "string"},
    },
    "required": ["fit_score", "intent_score", "stage", "reasoning"],
    "additionalProperties": False,
}

ENRICH_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "company": {"type": "string"},
        "title": {"type": "string"},
        "industry": {"type": "string"},
        "company_size": {"type": "string", "enum": ["smb", "mid", "enterprise", "unknown"]},
    },
    "required": ["name", "company", "title", "industry", "company_size"],
    "additionalProperties": False,
}


def enrich(llm: LLM, contact: Contact, raw_signal: dict) -> dict:
    """Stand-in for Clearbit/Apollo. Production: hit a real enrichment API."""
    response = llm.call(
        system="Infer firmographics from the signal payload. If unknown, say 'unknown' — never fabricate.",
        user=(
            f"Email: {contact.email}\n"
            f"Signal: {raw_signal}\n\n"
            "Return best-guess enrichment fields. company_size must be one of "
            "smb/mid/enterprise/unknown."
        ),
        json_schema=ENRICH_SCHEMA,
        max_tokens=2000,
    )
    return response.parsed


def score_contact(llm: LLM, brand: BrandBrain, contact: Contact, recent_actions: list[str]) -> dict:
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You score leads. Fit = ICP alignment (0-50). Intent = behavioral signals (0-50). MQL ≥ 50, SQL ≥ 75.",
        user=(
            f"Contact: {contact.name}, {contact.title} at {contact.company} ({contact.industry}, {contact.company_size}).\n"
            f"Recent actions:\n- " + "\n- ".join(recent_actions) + "\n\n"
            "Score and assign a stage."
        ),
        json_schema=SCORE_SCHEMA,
        max_tokens=2000,
    )
    return response.parsed


def personalize_touch(
    llm: LLM,
    brand: BrandBrain,
    contact: Contact,
    touch_type: str,
    last_action: str,
) -> dict:
    """Generate a personalized email for the next touch in the journey."""
    proof = brand.retrieve(f"{contact.industry} {touch_type}", k=2, doc_type="case_study")
    proof_text = "\n\n".join(d.text for d in proof) or "(no specific case study found)"

    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You write 1:1 nurture emails. Short, specific, no jargon. End with one clear question.",
        user=(
            f"Recipient: {contact.name}, {contact.title} at {contact.company}\n"
            f"Touch type: {touch_type}\n"
            f"Last action: {last_action}\n\n"
            f"Relevant proof:\n{proof_text}\n\n"
            'Return JSON: {"subject": "...", "body": "..."}. '
            "Body should be plain text, 80-120 words, no signature block."
        ),
        json_schema={
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["subject", "body"],
            "additionalProperties": False,
        },
        max_tokens=2000,
    )
    return response.parsed


def route_channel(contact: Contact) -> str:
    """Pick channel based on prior engagement."""
    history_actions = [h["action"] for h in contact.history]
    if "linkedin_engaged" in history_actions:
        return "linkedin"
    if "in_app_active" in history_actions:
        return "in_app"
    return "email"


def run_nurture_for_signal(
    llm: LLM,
    brand: BrandBrain,
    crm: CRM,
    eventbus: EventBus,
    email: str,
    signal: dict,
) -> dict | None:
    """Process one inbound signal. Returns the dispatched touch, if any."""
    contact = crm.upsert_contact(email=email, last_signal=signal["type"])

    if not contact.name:
        enriched = enrich(llm, contact, signal)
        contact = crm.upsert_contact(email=email, **enriched)

    recent = [h["action"] for h in contact.history[-5:]] + [signal["type"]]
    scored = score_contact(llm, brand, contact, recent)
    contact = crm.upsert_contact(
        email=email,
        fit_score=scored["fit_score"],
        intent_score=scored["intent_score"],
        stage=scored["stage"],
    )

    if scored["stage"] == "sql":
        eventbus.publish("lead.qualified_for_sales", {"email": email, "signal": signal})
        return None

    if not crm.can_send(email):
        return None

    touch = personalize_touch(
        llm, brand, contact, touch_type=signal["type"], last_action=signal["type"]
    )
    channel = route_channel(contact)
    crm.log(email, "touch_sent", f"{channel}: {touch['subject']}")
    eventbus.publish(
        "touch.delivered", {"email": email, "channel": channel, "touch": touch}
    )
    return {"channel": channel, **touch}
