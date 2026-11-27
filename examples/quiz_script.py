"""
Sample quiz script. Upload it on the website (Scripts page), or copy it
and change the prompt to fit your questions.

Your PC worker calls run(text, llm):
- text: everything you pasted or uploaded for the job.
- llm:  the local model. llm.chat(messages, schema=None) returns the
        model's reply as a string. With a JSON schema, the reply is
        forced to match it. llm.report(message, progress_pct=None) shows
        a progress line on the website.

run returns a list of polls. Each poll is a dict:
    {"question": str, "options": [str, ...], "correct_option_id": int,
     "explanation": str (optional)}

Ported from the original LM Studio quiz bot: the model only reformats
questions you wrote; it does not invent them.
"""

import json
import re

SYSTEM_PROMPT = (
    "You convert one multiple-choice quiz question into JSON. "
    "Input contains a question, choices, the correct answer and sometimes an explanation. "
    "Keep the original wording; do not invent or change content. "
    "Remove choice labels like 'A)', 'b.', '1-' from the options. "
    "correct_option_id is the 0-based index of the correct option. "
    "Include explanation only if the input has one. "
    "Return only JSON."
)

POLL_SCHEMA = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {"type": "array", "items": {"type": "string"}, "minItems": 2},
        "correct_option_id": {"type": "integer", "minimum": 0},
        "explanation": {"type": "string"},
    },
    "required": ["question", "options", "correct_option_id"],
}


def split_questions(text):
    """One question per block; blocks are separated by blank lines."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]


def to_poll(block, llm):
    reply = llm.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": block},
        ],
        schema=POLL_SCHEMA,
    )
    poll = json.loads(reply)
    options = poll["options"]
    idx = poll["correct_option_id"]
    if not isinstance(options, list) or len(options) < 2:
        raise ValueError("a poll needs at least 2 options")
    if not isinstance(idx, int) or not 0 <= idx < len(options):
        raise ValueError(f"correct_option_id {idx} is out of range")
    if not poll.get("explanation"):
        poll.pop("explanation", None)
    return poll


def run(text, llm):
    blocks = split_questions(text)
    polls = []
    for number, block in enumerate(blocks, start=1):
        llm.report(f"Question {number} of {len(blocks)}", (number - 1) * 100 // len(blocks))
        try:
            polls.append(to_poll(block, llm))
        except (ValueError, KeyError) as err:  # json errors are ValueErrors too
            raise ValueError(f"Question {number}: {err}") from None
    return polls
