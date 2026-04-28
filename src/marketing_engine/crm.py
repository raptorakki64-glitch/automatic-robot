import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Contact:
    email: str
    name: str = ""
    company: str = ""
    title: str = ""
    industry: str = ""
    company_size: str = ""
    fit_score: int = 0
    intent_score: int = 0
    stage: str = "lead"  # lead | mql | sql | customer
    last_signal: Optional[str] = None
    consent: bool = True
    suppressed: bool = False
    history: list[dict] = field(default_factory=list)

    @property
    def score(self) -> int:
        return self.fit_score + self.intent_score


@dataclass
class Deal:
    contact_email: str
    stage: str = "new"  # new | demo | proposal | won | lost
    last_activity_at: float = field(default_factory=time.time)
    notes: list[str] = field(default_factory=list)


class CRM:
    def __init__(self):
        self.contacts: dict[str, Contact] = {}
        self.deals: dict[str, Deal] = {}
        self.suppression: set[str] = set()

    def upsert_contact(self, email: str, **fields) -> Contact:
        c = self.contacts.get(email) or Contact(email=email)
        for k, v in fields.items():
            if hasattr(c, k) and v is not None:
                setattr(c, k, v)
        if email in self.suppression:
            c.suppressed = True
        self.contacts[email] = c
        return c

    def log(self, email: str, action: str, detail: str = ""):
        if email in self.contacts:
            self.contacts[email].history.append(
                {"at": time.time(), "action": action, "detail": detail}
            )

    def upsert_deal(self, email: str, **fields) -> Deal:
        d = self.deals.get(email) or Deal(contact_email=email)
        for k, v in fields.items():
            if hasattr(d, k) and v is not None:
                setattr(d, k, v)
        d.last_activity_at = time.time()
        self.deals[email] = d
        return d

    def suppress(self, email: str):
        self.suppression.add(email)
        if email in self.contacts:
            self.contacts[email].suppressed = True

    def can_send(self, email: str) -> bool:
        c = self.contacts.get(email)
        return bool(c and c.consent and not c.suppressed)
