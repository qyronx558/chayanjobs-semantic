import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

EMBEDDED_BODY_CHARS = 900


class Kind(StrEnum):
    JOB = "job"
    PRIVATE_JOB = "private_job"
    RESULT = "result"
    ADMIT_CARD = "admit_card"
    ANSWER_KEY = "answer_key"
    SYLLABUS = "syllabus"
    ADMISSION = "admission"
    NOTIFICATION = "notification"
    BLOG = "blog"
    COMPANY = "company"
    GUIDE = "guide"
    TOOL = "tool"


@dataclass(frozen=True)
class Document:
    kind: Kind
    id: str
    title: str
    url: str
    secondary: str = ""
    body: str = ""
    created_at: datetime | None = None
    closes_at: datetime | None = None

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.id}"

    def is_closed(self, now: datetime) -> bool:
        return self.closes_at is not None and self.closes_at < now

    def embedding_text(self) -> str:
        parts = (self.title, self.secondary, self.body[:EMBEDDED_BODY_CHARS])
        return ". ".join(part for part in parts if part)

    def embedding_hash(self) -> str:
        return hashlib.sha256(self.embedding_text().encode()).hexdigest()

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=_encode_datetime, ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, line: str) -> "Document":
        fields: dict[str, Any] = json.loads(line)
        for name in ("created_at", "closes_at"):
            if fields[name]:
                fields[name] = datetime.fromisoformat(fields[name])
        return cls(**{**fields, "kind": Kind(fields["kind"])})


def _encode_datetime(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"Cannot encode {type(value).__name__} in a document")
