"""Content generation loop: research → strategy → write → edit → publish."""

from .brand import BrandBrain
from .eventbus import EventBus
from .llm import LLM


TOPIC_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "angle": {"type": "string"},
                    "audience": {"type": "string"},
                    "score": {"type": "integer", "minimum": 0, "maximum": 100},
                    "rationale": {"type": "string"},
                },
                "required": ["title", "angle", "audience", "score", "rationale"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["topics"],
    "additionalProperties": False,
}

EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "approved": {"type": "boolean"},
        "issues": {"type": "array", "items": {"type": "string"}},
        "revised_text": {"type": "string"},
    },
    "required": ["approved", "issues", "revised_text"],
    "additionalProperties": False,
}


def research_and_score(llm: LLM, brand: BrandBrain, signals: list[str], n: int = 3) -> list[dict]:
    """Combined researcher + strategist: pick the top N topics for this week."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You are the editorial strategist. Choose topics that maximize ICP relevance and search demand.",
        user=(
            f"Pick the top {n} topics for this week.\n\n"
            "Signals to consider:\n- " + "\n- ".join(signals) + "\n\n"
            "Score each 0-100 on combined fit × demand × business priority. "
            "Return exactly N topics, ranked."
        ),
        json_schema=TOPIC_SCHEMA,
        thinking=True,
        max_tokens=8000,
    )
    return response.parsed["topics"][:n]


def write_post(llm: LLM, brand: BrandBrain, topic: dict) -> str:
    """Drafts a 600-900 word blog post on the topic."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You are a senior content writer. Produce publication-ready drafts.",
        user=(
            f"Write a 600-900 word blog post.\n\n"
            f"Title: {topic['title']}\n"
            f"Angle: {topic['angle']}\n"
            f"Audience: {topic['audience']}\n\n"
            "Use the brand voice from the style guide. Include one concrete example "
            "and a single soft CTA at the end. Output ONLY the post body in Markdown — "
            "no preamble, no meta-commentary."
        ),
        max_tokens=8000,
    )
    return response.text.strip()


def edit_post(llm: LLM, brand: BrandBrain, draft: str, topic: dict) -> dict:
    """Editor enforces style + flags unsupported claims."""
    response = llm.call(
        cached_system=brand.system_prompt(),
        system="You are the editor. You enforce the style guide and reject unsupported factual claims.",
        user=(
            f"Review this draft for the topic '{topic['title']}'.\n\n"
            "Reject if any factual claim lacks support in the brand context. "
            "Otherwise, return the draft with light copy edits.\n\n"
            f"DRAFT:\n{draft}"
        ),
        json_schema=EDIT_SCHEMA,
        max_tokens=8000,
    )
    return response.parsed


def run_content_loop(
    llm: LLM, brand: BrandBrain, eventbus: EventBus, signals: list[str], n: int = 1
) -> list[dict]:
    """One content cycle. Returns the published posts."""
    topics = research_and_score(llm, brand, signals, n=n)
    published = []
    for topic in topics:
        draft = write_post(llm, brand, topic)
        review = edit_post(llm, brand, draft, topic)
        if not review["approved"]:
            eventbus.publish(
                "content.flagged",
                {"topic": topic, "issues": review["issues"], "draft": draft},
            )
            continue
        post = {"topic": topic, "body": review["revised_text"]}
        eventbus.publish("content.published", post)
        published.append(post)
    return published
