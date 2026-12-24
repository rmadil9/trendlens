from dataclasses import dataclass


@dataclass
class Answer:
    text: str
    sources: list[dict]   # articles behind the answer; [1] in the text is the first one
    model: str | None     # None when no model was asked
