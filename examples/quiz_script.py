"""
Sample quiz script. Upload it on the website (Scripts page), or copy it
and change the prompt to fit your questions.

Your PC worker calls run(text, llm):
- text: everything you pasted or uploaded for the job.
- llm:  the local model. llm.chat(messages, schema=None) returns the
        model's reply as a string. With a JSON schema, the reply is
        forced to match it. llm.report(message, progress_pct=None) shows
        a progress line on the website. llm.send_poll(poll) sends one
        finished poll to Telegram right away, before the job ends.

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
- If the reply can't be sent to Telegram (the number is past the last
  option, or text is over Telegram's limits), that question is skipped and
  the job page says why. The job fails only if every question does.
"""

import json
import re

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


def to_poll(block, llm):
    data = json.loads(llm.chat(base_messages(block), schema=POLL_SCHEMA))
    options = [option.strip() for option in data["options"]]
    if data["correct_option_id"] >= len(options):
        raise ValueError(f"correct_option_id is {data['correct_option_id']}, but there are only {len(options)} options.")
    poll = {"question": data["question"].strip(), "options": options, "correct_option_id": data["correct_option_id"]}
    if data["explanation"].strip():
        poll["explanation"] = data["explanation"].strip()

    if len(poll["question"]) > QUESTION_MAX:
        raise ValueError(f"the question is longer than Telegram's {QUESTION_MAX} characters.")
    if any(len(option) > OPTION_MAX for option in options):
        raise ValueError(f"an option is longer than Telegram's {OPTION_MAX} characters.")
    if len(poll.get("explanation", "")) > EXPLANATION_MAX:
        raise ValueError(f"the explanation is longer than Telegram's {EXPLANATION_MAX} characters.")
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
            poll = to_poll(block, llm)
        except (ValueError, KeyError) as err:
            skipped.append(number)
            llm.report(f"Skipped question {number}: {err}")
            continue
        polls.append(poll)
        # Off to Telegram now, instead of after the last question.
        llm.send_poll(poll)
    if not polls:
        raise ValueError("Every question failed; see the skipped lines above.")
    if skipped:
        llm.report(f"Done with {len(polls)} of {len(blocks)} questions. Skipped: {', '.join(map(str, skipped))}.")
    return polls
