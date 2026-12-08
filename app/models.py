from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rule:
    id: int
    phrase: str
    category: str
    action: str          # "MASK" или "BLOCK"
    is_active: bool = True


@dataclass(frozen=True)
class Match:
    rule_id: int | None
    start: int           # позиция начала в исходной строке
    end: int             # позиция конца (не включительно)


@dataclass(frozen=True)
class TriggeredRule:
    rule_id: int | None
    category: str
    action: str


@dataclass
class FilterResult:
    decision: str                        # "ALLOW", "MASK" или "BLOCK"
    text: str | None                     # текст для публикации, при BLOCK — None
    triggered: list[TriggeredRule] = field(default_factory=list)


@dataclass
class SendOutcome:
    decision: str
    message: dict | None                 # сохранённое сообщение или None при BLOCK
