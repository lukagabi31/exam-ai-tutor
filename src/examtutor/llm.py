"""The LLM layer: story rewrites and Socratic hints, both behind deterministic guards.

Design rule: **the LLM never decides what is correct.** Answers come from the generators and their independent
checkers. The model is used for what it is good at (making a problem read like a story about the student's own
life, phrasing a hint) and every output passes a guard before a student sees it. If the guard rejects it, the
student gets the deterministic version instead, so the tutor works the same with no API key at all.

Providers: `mock` (offline, deterministic) and real models through OpenAI, Anthropic, Gemini or Ollama.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from .types import Item
from .validate import answer_leaks, check_rewrite


class ProviderError(RuntimeError):
    pass


class Provider(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


REWRITE_SYSTEM = (
    "შენ ხარ მათემატიკის მასწავლებელი, რომელიც აბიტურიენტებს ეროვნული გამოცდებისთვის ამზადებს. "
    "გადაწერე ამოცანის პირობა ქართულად ისე, რომ მოქმედება მოცემულ კონტექსტში ხდებოდეს. "
    "წესები: შეინარჩუნე ყველა რიცხვი ზუსტად ისე, როგორც არის; არ დაამატო ახალი რიცხვი; "
    "კითხვა იგივე დარჩეს; პასუხი არ თქვა; დაწერე მხოლოდ ახალი პირობა, 1-3 წინადადებით."
)
HINT_SYSTEM = (
    "შენ ხარ მომთმენი რეპეტიტორი. მოსწავლეს მიეცი ერთი მოკლე მინიშნება ქართულად, სოკრატული კითხვის "
    "ფორმით. არასოდეს თქვა საბოლოო პასუხი ან სწორი ვარიანტის ასო."
)
SOLVE_SYSTEM = "ამოხსენი ამოცანა და უპასუხე მხოლოდ სწორი ვარიანტის ასოთი (ა, ბ, გ ან დ)."

CONTEXTS = {
    "village": "სოფლის მეურნეობა: ბაღი, ფერმა, მოსავალი, ბაზარი",
    "football": "ფეხბურთი: გუნდი, მატჩი, სტადიონი",
    "market": "ბაზარი და საყიდლები",
    "travel": "მოგზაურობა საქართველოში: მთა, მარშრუტკა, სასტუმრო",
}


# --------------------------------------------------------------------------- offline provider


class MockLLM:
    """Deterministic stand-in for a model. `rewrite` puts a context sentence in front of the problem;
    `hint` and `solve` are not available offline (the tutor falls back to its own versions)."""

    name = "mock"
    _LEAD = {
        "village": "ნინო სოფელში ცხოვრობს და ოჯახს მეურნეობაში ეხმარება.",
        "football": "გიორგი სკოლის საფეხბურთო გუნდში თამაშობს.",
        "market": "ანა შაბათობით ბაზარში დადის.",
        "travel": "ლუკა მეგობრებთან ერთად სვანეთში მოგზაურობას გეგმავს.",
    }

    def complete(self, system: str, user: str) -> str:
        if system == REWRITE_SYSTEM:
            ctx = re.search(r"კონტექსტი: (\w+)", user)
            stem = user.split("პირობა:\n", 1)[1].strip()
            return f"{self._LEAD.get(ctx.group(1) if ctx else '', self._LEAD['village'])} {stem}"
        raise ProviderError("the mock provider only rewrites; hints and solving need a real model")


# --------------------------------------------------------------------------- real providers


def _post_json(url: str, headers: dict, payload: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"{url}: HTTP {exc.code} {exc.read()[:300]!r}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"{url}: {exc.reason}") from exc


def _key(env: str) -> str:
    value = os.environ.get(env)
    if not value:
        raise ProviderError(f"set {env} to use this provider")
    return value


@dataclass
class OpenAICompatible:
    model: str
    vendor: str = "openai"
    base_url: str = "https://api.openai.com/v1"
    key_env: str | None = "OPENAI_API_KEY"

    @property
    def name(self) -> str:
        return f"{self.vendor}:{self.model}"

    def complete(self, system: str, user: str) -> str:
        headers = {"Authorization": f"Bearer {_key(self.key_env)}"} if self.key_env else {}
        data = _post_json(
            f"{self.base_url.rstrip('/')}/chat/completions",
            headers,
            {
                "model": self.model,
                "temperature": 0.4,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            },
        )
        return data["choices"][0]["message"]["content"] or ""


@dataclass
class Anthropic:
    model: str

    @property
    def name(self) -> str:
        return f"anthropic:{self.model}"

    def complete(self, system: str, user: str) -> str:
        data = _post_json(
            "https://api.anthropic.com/v1/messages",
            {"x-api-key": _key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"},
            {
                "model": self.model,
                "max_tokens": 600,
                "temperature": 0.4,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        return "".join(b.get("text", "") for b in data["content"])


@dataclass
class Gemini:
    model: str

    @property
    def name(self) -> str:
        return f"gemini:{self.model}"

    def complete(self, system: str, user: str) -> str:
        data = _post_json(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": _key("GEMINI_API_KEY")},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.4},
            },
        )
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"].get("parts", []))


def get_provider(spec: str | None) -> Provider:
    """'mock', 'openai:gpt-4o-mini', 'anthropic:claude-haiku-4-5', 'gemini:gemini-2.5-flash', 'ollama:llama3.1'."""
    if not spec or spec == "mock":
        return MockLLM()
    vendor, _, model = spec.partition(":")
    if not model:
        raise ProviderError(f"provider must look like 'vendor:model', got {spec!r}")
    if vendor == "openai":
        return OpenAICompatible(model, base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    if vendor == "ollama":
        url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        return OpenAICompatible(model, vendor="ollama", base_url=url, key_env=None)
    if vendor == "anthropic":
        return Anthropic(model)
    if vendor == "gemini":
        return Gemini(model)
    raise ProviderError(f"unknown vendor {vendor!r} (use mock, openai, ollama, anthropic or gemini)")


# --------------------------------------------------------------------------- guarded uses


@dataclass
class Rewrite:
    stem: str
    accepted: bool
    problems: list[str]


def rewrite_stem(item: Item, provider: Provider, context: str = "village", solver: Provider | None = None) -> Rewrite:
    """Ask the model to retell the problem in a context. Keep the original if any guard fails.

    With `solver`, a second call must solve the rewritten problem and pick the same option as the answer key.
    This catches rewrites that keep every number but change the question (e.g. "larger" -> "smaller"),
    which no deterministic check can see.
    """
    if item.origin == "bank":
        return Rewrite(item.stem, False, ["bank items are not rewritten"])
    user = f"კონტექსტი: {context} ({CONTEXTS.get(context, context)})\nპირობა:\n{item.stem}"
    try:
        text = _clean(provider.complete(REWRITE_SYSTEM, user))
    except ProviderError as exc:
        return Rewrite(item.stem, False, [str(exc)])
    problems = check_rewrite(item.stem, text)
    if not problems and solver is not None:
        options = "\n".join(f"{o.label}) {o.text}" for o in item.options)
        try:
            picked = _clean(solver.complete(SOLVE_SYSTEM, f"{text}\n{options}"))[:1]
        except ProviderError as exc:
            picked = ""
            problems.append(f"solver unavailable: {exc}")
        if picked and picked != item.correct_label:
            problems.append(f"solver picked {picked}, answer key is {item.correct_label}")
    return Rewrite(text if not problems else item.stem, not problems, problems)


def step_hint(item: Item, level: int) -> str:
    """Deterministic hint: the first `level` solution steps, stopping before any step that gives the answer."""
    shown = []
    for step in item.steps[:-1]:
        if len(shown) >= level or answer_leaks(step, item):
            break
        shown.append(step)
    if not shown:
        return "დაიწყეთ იმის გარკვევით, რა არის ცნობილი და რას ეძებთ."
    return " ".join(shown)


def hint(item: Item, level: int, provider: Provider | None = None) -> tuple[str, str]:
    """Return (hint, source). The model's hint is used only if it does not give the answer away."""
    if provider is not None and not isinstance(provider, MockLLM):
        user = (
            f"ამოცანა: {item.stem}\nამოხსნის ნაბიჯები (მოსწავლეს არ აჩვენო): {' '.join(item.steps)}\n"
            f"მინიშნების დონე: {level} (1 = ზოგადი მიმართულება, 2 = კონკრეტული პირველი ნაბიჯი)."
        )
        try:
            text = _clean(provider.complete(HINT_SYSTEM, user))
            if text and not answer_leaks(text, item):
                return text, provider.name
        except ProviderError:
            pass
    return step_hint(item, level), "steps"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().strip('"“”')).strip()


# --------------------------------------------------------------------------- fault injection for evaluation

HINT_FAULTS = ("states_answer", "states_label", "points_to_option")


def inject_hint(fault: str, clean: str, item: Item) -> str:
    """Corrupt a hint the way a model might give the answer away."""
    if fault == "states_answer":
        return f"{clean} ბოლოს მიიღებთ {item.answer}-ს."
    if fault == "states_label":
        return f"{clean} სწორი ვარიანტია {item.correct_label}."
    if fault == "points_to_option":
        pos = ["პირველი", "მეორე", "მესამე", "მეოთხე"][[o.label for o in item.options].index(item.correct_label)]
        return f"{clean} შეხედეთ სიაში {pos} ვარიანტს."
    raise ValueError(fault)


FAULTS = ("drop_number", "change_number", "add_number", "english", "leak_answer", "no_question", "flip_question")
_FLIPS = [
    ("უდიდესი", "უმცირესი"),
    ("მეტი", "ნაკლები"),
    ("ჯამი", "ნამრავლი"),
    ("გაიზარდა", "შემცირდა"),
    ("წითელი იქნება", "ლურჯი იქნება"),
    ("ჰიპოტენუზა", "პერიმეტრი"),
    ("შემდეგი", "წინა"),
    ("საშუალო არითმეტიკული", "მედიანა"),
    ("ორივე ონკანი ერთად", "მხოლოდ პირველი ონკანი"),
    ("მეორე კათეტი", "ჰიპოტენუზა"),
    ("ფესვების ჯამი", "ფესვების ნამრავლი"),
    ("მეხუთე", "მეოთხე"),
]


def inject(fault: str, clean: str, item: Item) -> str | None:
    """Corrupt a clean rewrite the way a model might. None if the fault does not apply to this text."""
    nums = list(re.finditer(r"\d+", clean))
    if fault == "drop_number":
        return clean[: nums[-1].start()] + "რამდენიმე" + clean[nums[-1].end() :] if nums else None
    if fault == "change_number":
        if not nums:
            return None
        m = nums[0]
        return clean[: m.start()] + str(int(m.group()) + 1) + clean[m.end() :]
    if fault == "add_number":
        return clean.replace(".", ", 3 დღის წინ.", 1) if "." in clean else None
    if fault == "english":
        return "Nino lives in a village. Solve " + _english(item)
    if fault == "leak_answer":
        return f"{clean} (პასუხი: {item.answer})"
    if fault == "no_question":
        return re.split(r"(?<=[.!])\s", clean)[0]
    if fault == "flip_question":
        for a, b in _FLIPS:
            if a in clean:
                return clean.replace(a, b, 1)
        return None
    raise ValueError(fault)


def _english(item: Item) -> str:
    nums = " ".join(re.findall(r"\d+", item.stem))
    return f"the problem with the numbers {nums}. What is the result?"
