"""Core agent logic: prompt generation, sample-input generation, and test execution."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources
from typing import Iterator

from anthropic import Anthropic

from . import config


# ---------------------------------------------------------------------------
# Prompt loading
# ---------------------------------------------------------------------------

def _load_packaged_prompt(filename: str) -> str:
    """Load a system prompt bundled with the package."""
    from pathlib import Path
    prompts_dir = Path(__file__).parent / "prompts"
    return (prompts_dir / filename).read_text(encoding="utf-8")


SYSTEM_PROMPT_MASTER = _load_packaged_prompt("system.md")
SYSTEM_INPUT_GENERATOR = _load_packaged_prompt("input_generator.md")


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class GenerationResult:
    """Result of a prompt-generation turn."""
    raw_response: str
    generated_prompt: str | None
    rationale: str | None
    needs_clarification: bool


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

_PROMPT_RE = re.compile(
    r"<generated_prompt>\s*(.*?)\s*</generated_prompt>",
    re.DOTALL | re.IGNORECASE,
)
_RATIONALE_RE = re.compile(
    r"<rationale>\s*(.*?)\s*</rationale>",
    re.DOTALL | re.IGNORECASE,
)
_VARIABLE_RE = re.compile(r"\{\{\s*([A-Z0-9_]+)\s*\}\}")


def parse_response(text: str) -> GenerationResult:
    """Extract <generated_prompt> and <rationale> blocks from the model's output."""
    prompt_match = _PROMPT_RE.search(text)
    rationale_match = _RATIONALE_RE.search(text)

    generated_prompt = prompt_match.group(1).strip() if prompt_match else None
    rationale = rationale_match.group(1).strip() if rationale_match else None

    return GenerationResult(
        raw_response=text,
        generated_prompt=generated_prompt,
        rationale=rationale,
        needs_clarification=generated_prompt is None,
    )


def extract_variables(prompt: str) -> list[str]:
    """Return unique {{VARIABLE}} placeholders found in the prompt, in order of first appearance."""
    seen: list[str] = []
    for match in _VARIABLE_RE.finditer(prompt):
        name = match.group(1)
        if name not in seen:
            seen.append(name)
    return seen


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class PromptMasterAgent:
    """Stateful conversational agent that builds and tests prompts."""

    def __init__(self, api_key: str, model: str | None = None) -> None:
        self.client = Anthropic(api_key=api_key)
        self.model = model or config.get_model()
        self.history: list[dict] = []

    # -- prompt generation ---------------------------------------------------

    def chat(self, user_message: str) -> GenerationResult:
        """Send a user message to the Prompt Master agent and parse the response."""
        self.history.append({"role": "user", "content": user_message})
        response = self.client.messages.create(
            model=self.model,
            max_tokens=config.DEFAULT_MAX_TOKENS,
            system=SYSTEM_PROMPT_MASTER,
            messages=self.history,
        )
        assistant_text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        self.history.append({"role": "assistant", "content": assistant_text})
        return parse_response(assistant_text)

    def chat_stream(self, user_message: str) -> Iterator[str]:
        """Streaming variant: yields text chunks as they arrive.

        The full assistant message is appended to history once streaming completes.
        Callers should call `parse_last_response()` afterwards if they need the parsed result.
        """
        self.history.append({"role": "user", "content": user_message})
        collected: list[str] = []
        with self.client.messages.stream(
            model=self.model,
            max_tokens=config.DEFAULT_MAX_TOKENS,
            system=SYSTEM_PROMPT_MASTER,
            messages=self.history,
        ) as stream:
            for text in stream.text_stream:
                collected.append(text)
                yield text
        full_text = "".join(collected)
        self.history.append({"role": "assistant", "content": full_text})

    def parse_last_response(self) -> GenerationResult | None:
        """Parse the most recent assistant message in history."""
        for message in reversed(self.history):
            if message["role"] == "assistant":
                return parse_response(message["content"])
        return None

    def reset(self) -> None:
        self.history.clear()

    # -- input generation & test execution ----------------------------------

    def generate_sample_inputs(self, prompt: str) -> dict[str, str]:
        """Ask Claude to produce realistic sample values for each {{VARIABLE}}."""
        variables = extract_variables(prompt)
        if not variables:
            return {}

        user_msg = (
            f"Generate realistic sample values for these variables: {variables}\n\n"
            "The prompt where they will be inserted is:\n\n"
            f"---\n{prompt}\n---"
        )
        response = self.client.messages.create(
            model=self.model,
            max_tokens=config.DEFAULT_MAX_TOKENS,
            system=SYSTEM_INPUT_GENERATOR,
            messages=[{"role": "user", "content": user_msg}],
        )
        text = "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
        # Strip accidental markdown fences just in case.
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {var: "[falha ao gerar input]" for var in variables}
        return {k: str(v) for k, v in data.items()}

    def run_generated_prompt(self, prompt: str, variables: dict[str, str]) -> str:
        """Execute the generated prompt with filled-in variables and return Claude's response."""
        filled = prompt
        for name, value in variables.items():
            filled = filled.replace("{{" + name + "}}", value)
            filled = filled.replace("{{ " + name + " }}", value)

        response = self.client.messages.create(
            model=self.model,
            max_tokens=config.DEFAULT_MAX_TOKENS,
            messages=[{"role": "user", "content": filled}],
        )
        return "".join(
            block.text for block in response.content if block.type == "text"
        ).strip()
