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

Write one question per block, with a blank line between blocks. The
model turns each block into one poll. Ported from the original LM Studio
quiz bot: the model only reformats questions you wrote; it does not
invent them.

How the model is kept on track:
- A detailed system prompt plus three worked examples (English, Arabic,
  and a * mark on the correct choice).
- Strict JSON: the reply is forced to match POLL_SCHEMA, with no extra
  fields. The model writes the correct option's text before its number,
  which helps small models pick the right number.
- The reply is checked (number in range, matches the text, Telegram's
  length limits). If something is wrong, the model is told what and asked
  to fix it, up to MAX_ATTEMPTS times in total.
- A question that still fails is skipped (the job page says which and
  why); the job fails only if every question does.
"""

import json
import re

MAX_ATTEMPTS = 2  # each attempt is one model call; CPU models are slow
QUESTION_MAX, OPTION_MAX, EXPLANATION_MAX = 300, 100, 200  # Telegram's limits

SYSTEM_PROMPT = """You convert one multiple-choice quiz question into a JSON object for a Telegram quiz poll.

The input has a question, its choices, the correct answer, and sometimes an explanation. It can be in any language, often English or Arabic.

Fields:
- "question": the question text, copied exactly.
- "options": every choice, in the original order, copied exactly.
- "correct_answer": the full text of the correct choice, copied exactly from "options".
- "correct_option_id": the position of the correct choice in "options", counting from 0. The first choice is 0, the second is 1, the third is 2.
- "explanation": the explanation, copied exactly, or "" if the input has none.

Rules:
- Copy text exactly. Do not translate, correct, shorten or reword anything.
- Never add a question, choice or explanation that is not in the input.
- Remove numbering and labels: "1.", "Q3:", "A)", "b.", "(c)", "2-", "أ)", "ب-".
- The correct answer may be given as a label ("Answer: B" means the second choice), as text ("Answer: Cairo"), or as a mark such as * or (correct) after a choice. Remove that mark from the choice text.
- Remove the answer line and the "Explanation:" label from the other fields.
- Return only the JSON object."""

EXAMPLES = [
    (
        "2. What is the largest planet in our solar system?\n"
        "A) Earth\nB) Jupiter\nC) Saturn\nD) Mars\n"
        "Answer: B",
        {
            "question": "What is the largest planet in our solar system?",
            "options": ["Earth", "Jupiter", "Saturn", "Mars"],
            "correct_answer": "Jupiter",
            "correct_option_id": 1,
            "explanation": "",
        },
    ),
    (
        "ما هو أطول نهر في العالم؟\n"
        "أ) الأمازون\nب) النيل\nج) المسيسيبي\n"
        "الإجابة: النيل\n"
        "الشرح: يبلغ طول نهر النيل حوالي 6650 كيلومترا.",
        {
            "question": "ما هو أطول نهر في العالم؟",
            "options": ["الأمازون", "النيل", "المسيسيبي"],
            "correct_answer": "النيل",
            "correct_option_id": 1,
            "explanation": "يبلغ طول نهر النيل حوالي 6650 كيلومترا.",
        },
    ),
    (
        "Which gas do plants take in?\nOxygen\nCarbon dioxide *\nNitrogen",
        {
            "question": "Which gas do plants take in?",
            "options": ["Oxygen", "Carbon dioxide", "Nitrogen"],
            "correct_answer": "Carbon dioxide",
            "correct_option_id": 1,
            "explanation": "",
        },
    ),
]

# Marks that show the correct choice in the input; they must not stay in the poll.
MARK_RE = re.compile(r"\s*(\*+|\(correct\)|✓|✔)\s*$", re.IGNORECASE)

NON_EMPTY = {"type": "string", "minLength": 1}
POLL_SCHEMA = {
    "type": "object",
    "properties": {
        "question": NON_EMPTY,
        "options": {"type": "array", "items": NON_EMPTY, "minItems": 2, "maxItems": 10},
        "correct_answer": NON_EMPTY,
        # llama.cpp cannot limit integers by minimum/maximum, so list them.
        "correct_option_id": {"type": "integer", "enum": list(range(10))},
        "explanation": {"type": "string"},
    },
    "required": ["question", "options", "correct_answer", "correct_option_id", "explanation"],
    "additionalProperties": False,
}


def split_questions(text):
    """One question per block; blocks are separated by blank lines."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]


def base_messages(block):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for example_input, example_output in EXAMPLES:
        messages.append({"role": "user", "content": example_input})
        messages.append({"role": "assistant", "content": json.dumps(example_output, ensure_ascii=False)})
    messages.append({"role": "user", "content": block})
    return messages


def problems_in(reply):
    """What is wrong with the model's reply, as sentences the model can act on."""
    try:
        poll = json.loads(reply)
    except ValueError:
        return ["The reply is not valid JSON."]
    problems = []
    options = poll.get("options") or []
    idx = poll.get("correct_option_id")
    answer = str(poll.get("correct_answer", "")).strip()
    marked = [option for option in options if MARK_RE.search(option)]
    for option in marked:
        problems.append(f"The option \"{option}\" still has the mark that shows the correct answer. Remove the mark.")
    if MARK_RE.search(answer):
        problems.append(f"correct_answer \"{answer}\" still has the mark. Remove it.")
    if not isinstance(idx, int) or not 0 <= idx < len(options):
        problems.append(f"correct_option_id is {idx}, but there are only {len(options)} options (0 to {len(options) - 1}).")
    elif not marked and options[idx].strip() != answer:
        same = [i for i, option in enumerate(options) if option.strip() == answer]
        hint = f"correct_answer matches options[{same[0]}], so correct_option_id should be {same[0]}." if same else (
            "correct_answer must be copied exactly from one of the options."
        )
        problems.append(f"correct_answer is \"{answer}\", but options[{idx}] is \"{options[idx]}\". {hint}")
    if len(set(options)) != len(options):
        problems.append("Two options have the same text.")
    if len(poll.get("question", "")) > QUESTION_MAX:
        problems.append(f"The question is longer than Telegram's {QUESTION_MAX} characters.")
    if any(len(option) > OPTION_MAX for option in options):
        problems.append(f"An option is longer than Telegram's {OPTION_MAX} characters.")
    if len(poll.get("explanation", "")) > EXPLANATION_MAX:
        problems.append(f"The explanation is longer than Telegram's {EXPLANATION_MAX} characters.")
    return problems


def to_poll(block, llm):
    messages = base_messages(block)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        reply = llm.chat(messages, schema=POLL_SCHEMA)
        problems = problems_in(reply)
        if not problems:
            break
        if attempt == MAX_ATTEMPTS:
            raise ValueError(" ".join(problems))
        # Show the model its own reply and what to fix.
        messages = messages + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": "Your JSON has a problem: " + " ".join(problems) + " Return the corrected JSON."},
        ]

    data = json.loads(reply)
    poll = {
        "question": data["question"].strip(),
        "options": [option.strip() for option in data["options"]],
        "correct_option_id": data["correct_option_id"],
    }
    if data["explanation"].strip():
        poll["explanation"] = data["explanation"].strip()
    return poll


def run(text, llm):
    """
    A question the model can't get right is skipped, and the job page says
    which one and why, so the other questions are still sent.
    """
    blocks = split_questions(text)
    if not blocks:
        raise ValueError("No questions found. Put one question per block, with a blank line between blocks.")
    polls, skipped = [], []
    for number, block in enumerate(blocks, start=1):
        llm.report(f"Question {number} of {len(blocks)}", (number - 1) * 100 // len(blocks))
        try:
            polls.append(to_poll(block, llm))
        except (ValueError, KeyError) as err:
            skipped.append(number)
            llm.report(f"Skipped question {number}: {err}")
    if not polls:
        raise ValueError("Every question failed; see the skipped lines above.")
    if skipped:
        llm.report(f"Done with {len(polls)} of {len(blocks)} questions. Skipped: {', '.join(map(str, skipped))}.")
    return polls
