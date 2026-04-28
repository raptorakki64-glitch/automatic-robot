from dataclasses import dataclass, field


@dataclass
class Doc:
    source: str
    doc_type: str
    text: str


class BrandBrain:
    """In-memory knowledge base. Production: swap for pgvector + embeddings."""

    def __init__(self):
        self.docs: list[Doc] = []

    def ingest(self, source: str, doc_type: str, text: str):
        self.docs.append(Doc(source=source, doc_type=doc_type, text=text))

    def by_type(self, doc_type: str) -> list[Doc]:
        return [d for d in self.docs if d.doc_type == doc_type]

    def retrieve(self, query: str, k: int = 5, doc_type: str | None = None) -> list[Doc]:
        candidates = self.by_type(doc_type) if doc_type else self.docs
        terms = [t.lower() for t in query.split() if len(t) > 3]
        scored = []
        for d in candidates:
            text_lower = d.text.lower()
            score = sum(text_lower.count(t) for t in terms)
            if score:
                scored.append((score, d))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [d for _, d in scored[:k]]

    def system_prompt(self) -> str:
        """Stable, cacheable prefix: style guide + ICP + product positioning."""
        sections = []
        for label, doc_type in [
            ("STYLE GUIDE", "style_guide"),
            ("IDEAL CUSTOMER PROFILE", "icp"),
            ("PRODUCT POSITIONING", "product"),
            ("PROOF POINTS", "case_study"),
        ]:
            docs = self.by_type(doc_type)
            if docs:
                sections.append(f"# {label}\n\n" + "\n\n".join(d.text for d in docs))
        return "\n\n---\n\n".join(sections)
