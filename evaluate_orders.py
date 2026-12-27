"""Small, audit-friendly evaluation for a single-item rental request."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from http.client import HTTPConnection
from pathlib import Path


@dataclass(frozen=True)
class Case:
    id: str
    text: str
    stock: int
    expected: int | None


def load_cases(path: Path = Path(__file__).with_name("cases.jsonl")) -> list[Case]:
    cases = [Case(**json.loads(line)) for line in path.read_text("utf-8").splitlines() if line.strip()]
    if not cases or len({c.id for c in cases}) != len(cases):
        raise ValueError("Provide nonempty cases with unique IDs")
    for case in cases:
        if type(case.stock) is not int or case.stock < 0:
            raise ValueError(f"{case.id}: invalid stock")
        if case.expected is not None and (type(case.expected) is not int or case.expected <= 0):
            raise ValueError(f"{case.id}: invalid quantity")
    return cases


WORDS = {"two": 2, "three": 3, "four": 4, "du": 2, "tris": 3, "trimis": 3, "keturis": 4}
NUMBER = re.compile(r"\b(?:[0-9]+|" + "|".join(WORDS) + r")\b", re.I)


def as_number(token: str) -> int:
    return int(token) if token.isdecimal() else WORDS[token.casefold()]


def route(quantity: int | None, stock: int) -> str:
    if quantity is None:
        return "review"
    return "shortage" if quantity > stock else "enough"


def validate(text: str, proposal: dict) -> int | None:
    """Check that the proposed quantity occurs in a verbatim evidence span."""
    if not isinstance(proposal, dict) or set(proposal) != {"quantity", "quote"}:
        raise ValueError("Expected quantity and quote")
    q, quote = proposal["quantity"], proposal["quote"]
    if q is None and quote == "":
        return None
    if type(q) is not int or q < 1 or not isinstance(quote, str) or not quote:
        raise ValueError("Invalid quantity or quote")
    # Match token boundaries in the ORIGINAL to reject '2' copied out of '12'.
    for occurrence in re.finditer(re.escape(quote), text):
        for token in NUMBER.finditer(text):
            if occurrence.start() <= token.start() and token.end() <= occurrence.end():
                if as_number(token.group()) == q:
                    return q
    raise ValueError("No matching source quantity")


def last_number(text: str) -> dict:
    tokens = list(NUMBER.finditer(text))
    if not tokens:
        return {"quantity": None, "quote": ""}
    token = tokens[-1].group()
    return {"quantity": as_number(token), "quote": token}


def commitment_rule(text: str) -> dict:
    """Small, intentionally incomplete baseline. No labels or stock sent here."""
    review = {"quantity": None, "quote": ""}
    if re.search(r"\b(deciding|hold off|svarstome|nerezervuokite|add|pridėkite|or|arba|"
                 r"maybe|galbūt|if|jei|not|ne|cancel|pause)\b", text, re.I):
        return review
    # Splitting an amount, decimal or range could invent a smaller order.
    if re.search(r"\d\s*[-–—/.,]\s*\d|[-−]\s*\d", text):
        return review
    selected = None
    correcting = False
    for raw in re.split(r"[,;.!–—]|\s+-\s+", text):
        clause = raw.strip()
        if not clause:
            continue
        if re.fullmatch(r"actually|correction|tikslinu", clause, re.I):
            correcting = True
            continue
        revision = correcting or re.search(r"\b(change|make that|keičiame)\b", clause, re.I)
        if "?" in clause or re.match(r"(could|would|can|ar|kiek)\b", clause, re.I):
            if revision or not re.search(r"\b(price|budget|cost|cheaper|kain\w*|sumą|biudžet\w*|nuolaid\w*)\b",
                                         clause, re.I):
                return review
            continue
        values = NUMBER.findall(clause)
        if not revision and not re.search(r"\b(take|need|book|confirmed|imam|imame|reikia|"
                                          r"apsistojome|užsakome)\b", clause, re.I):
            if values and not re.match(r"(delivery|reference|atsiimsime)\b", clause, re.I):
                return review
            continue
        # Two quantities are valid only in an explicit replacement, e.g. from 10 to 12.
        if len(values) != 1 and not (revision and len(values) == 2 and
                                     re.search(r"\b(from .+ to|iš .+ į)\b", clause, re.I)):
            return review
        if selected and (not revision or len(values) == 2) and selected["quantity"] != as_number(values[0]):
            return review
        selected = {"quantity": as_number(values[-1]), "quote": clause}
        correcting = False
    return review if correcting or selected is None else selected


PROMPT = """Read this single fictional English or Lithuanian rental request.
Return a JSON object with quantity (positive integer or null) and quote (string).
Choose the final committed total. A question about a different price is not a change.
Ignore times and reference IDs. Copy the exact words supporting the quantity.
If undecided, paused, ambiguous or the total is not stated directly, return
{"quantity": null, "quote": ""}. No explanation. Request follows:
"""


def ollama(text: str, model: str) -> dict:
    """Talk only to a running loopback server. Do not fetch models or follow redirects."""
    request = {"model": model, "stream": False, "format": "json", "prompt": PROMPT + text,
               "options": {"temperature": 0, "seed": 17}}
    conn = HTTPConnection("127.0.0.1", 11434, timeout=120)
    try:
        conn.request("POST", "/api/generate", json.dumps(request).encode(),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama returned HTTP {response.status} for {model}")
        body = json.loads(response.read())
        if not isinstance(body, dict) or not isinstance(body.get("response"), str):
            raise ValueError("Invalid response envelope")
        return json.loads(body["response"])
    finally:
        conn.close()


@dataclass(frozen=True)
class Outcome:
    id: str
    expected: int | None
    quantity: int | None
    expected_route: str
    action: str
    quote: str
    error: str | None

    @property
    def correct(self) -> bool:
        return self.error is None and self.quantity == self.expected


def evaluate(case: Case, reader) -> Outcome:
    error, quote, q = None, "", None
    try:
        proposal = reader(case.text)
        q = validate(case.text, proposal)
        quote = proposal["quote"]
    except ValueError as exc:
        # Invalid output is held for review and never earns a correct decision.
        error = str(exc)
    return Outcome(case.id, case.expected, q, route(case.expected, case.stock),
                   route(q, case.stock), quote, error)


def metrics(results: list[Outcome]) -> dict[str, int]:
    shortages = [r for r in results if r.expected_route == "shortage"]
    return {
        "cases": len(results),
        "exact": sum(r.correct for r in results),
        "shortages": len(shortages),
        "shortages_found": sum(r.action == "shortage" for r in shortages),
        "false_shortages": sum(r.action == "shortage" and r.expected_route != "shortage"
                               for r in results),
        "invalid": sum(r.error is not None for r in results),
    }
