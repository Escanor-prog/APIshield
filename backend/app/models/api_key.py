from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ApiKeyContext:
    id: int
    key: UUID
    rate_limit: int
