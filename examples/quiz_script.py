"""
Sample quiz script. Upload it on the website (Scripts page), or copy it
and change it to fit your questions.

Your PC worker calls run(text, llm):
- text: everything you pasted or uploaded for the job.
- llm:  the local model. llm.chat(messages, schema=None) returns the
        model's reply as a string. With a JSON schema, the reply is
        forced to match it. llm.report(message, progress_pct=None) shows
        a progress line on the website.

run returns a list of polls. Each poll is a dict:
    {"question": str, "options": [str, ...], "correct_option_id": int,
     "explanation": str (optional)}

Write one question per block, with a blank line between blocks:

    What is the capital of Egypt?
    A) Alexandria
    B) Cairo
    Answer: B
    Explanation: Cairo has been the capital since 969.

How it works:
1. Python reads the block itself when it follows the format above.
   Labels can be A) a. 1- 2) (1) or Arabic letters like أ) ب-, and the
   answer can be the label or the option's text. No model is needed.
2. Only a block Python cannot read goes to the model. The model copies
   the parts out and names the correct option as text; Python then works
   out its number and checks that no text was changed or made up.

Ported from the original LM Studio quiz bot: the model only reformats
questions you wrote; it never invents them.
"""

import json
import re

# ---------------------------------------------------------------------------
# 1. Reading a block without the model
# ---------------------------------------------------------------------------

ARABIC_LETTERS = "أبجدهوزحطي"
OPTION_RE = re.compile(
    r"^\s*\(?\s*(?P<label>[A-Ja-j]|\d{1,2}|[" + ARABIC_LETTERS + r"]|هـ)\s*[)\.\-:]\s*(?P<text>\S.*)$"
)
ANSWER_RE = re.compile(
    r"^\s*(?:correct\s+answer|correct|answer|ans|الإجابة الصحيحة|الإجابة|الاجابة|الجواب)\s*[:\-=]\s*(?P<text>.+)$",
    re.IGNORECASE,
)
EXPLANATION_RE = re.compile(
    r"^\s*(?:explanation|reason|why|note|الشرح|التفسير|السبب|التوضيح)\s*[:\-=]\s*(?P<text>.*)$",
    re.IGNORECASE,
)
QUESTION_NUMBER_RE = re.compile(r"^\s*(?:q(?:uestion)?\s*\d+\s*[:.)\-]|\d+\s*[.)\-]|سؤال\s*\d+\s*[:.)\-])\s*", re.IGNORECASE)
CORRECT_MARK_RE = re.compile(r"\s*(?:\*|\(correct\)|✓|✔)\s*$", re.IGNORECASE)


def split_questions(text):
    """One question per block; blocks are separated by blank lines."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]


def normalize(text):
    """Lower case, single spaces, no edge punctuation: for comparing text."""
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text.strip(" .,:;!?،؟")


def label_key(label):
    label = label.strip().strip("().-: ").lower()
    return "ه" if label == "هـ" else label


def parse_block(block):
    """
    Return a poll when the block follows the usual format, or None when
    it does not (then the model gets it).
    """
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    question_lines, labels, options, answer, explanation_lines = [], [], [], None, []
    marked = None  # an option marked with * or (correct)
    in_explanation = False

    for number, line in enumerate(lines):
        if m := ANSWER_RE.match(line):
            answer = m["text"].strip()
            in_explanation = False
            continue
        if in_explanation:
            explanation_lines.append(line)
            continue
        if m := EXPLANATION_RE.match(line):
            in_explanation = True
            explanation_lines.append(m["text"])
            continue
        m = OPTION_RE.match(line)
        # The first line is always the question, even when it starts with "1."
        if m and number > 0 and answer is None:
            text = m["text"].strip()
            if CORRECT_MARK_RE.search(text):
                text = CORRECT_MARK_RE.sub("", text)
                marked = len(options)
            labels.append(label_key(m["label"]))
            options.append(text)
            continue
        if options or answer is not None:
            return None  # text after the options that we don't understand
        question_lines.append(line)

    if not question_lines or len(options) < 2 or len(set(labels)) != len(labels):
        return None
    if answer is not None:
        correct = find_answer(answer, options, labels)
    else:
        correct = marked
    if correct is None:
        return None

    poll = {
        "question": QUESTION_NUMBER_RE.sub("", "\n".join(question_lines), count=1).strip(),
        "options": options,
        "correct_option_id": correct,
    }
    explanation = "\n".join(explanation_lines).strip()
    if explanation:
        poll["explanation"] = explanation
    return poll if poll["question"] else None


def find_answer(answer, options, labels=None):
    """
    The index of the option the answer names, or None if it is unclear.
    The answer can be a label ("B", "b)", "2"), the option's text, or
    both ("B) Cairo").
    """
    by_text = [i for i, option in enumerate(options) if normalize(option) == normalize(answer)]
    by_label = []
    if labels:
        key = label_key(answer)
        by_label = [i for i, label in enumerate(labels) if label == key]
        if m := OPTION_RE.match(answer):  # "B) Cairo"
            both = [i for i, label in enumerate(labels) if label == label_key(m["label"])]
            if both and normalize(options[both[0]]) == normalize(m["text"]):
                return both[0]
    found = set(by_text) | set(by_label)
    return found.pop() if len(found) == 1 else None


# ---------------------------------------------------------------------------
# 2. Asking the model when Python cannot read the block
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You copy one multiple-choice quiz question into JSON.\n"
    "Rules:\n"
    "- Copy the question and every choice exactly as written. Do not translate, fix or add anything.\n"
    "- Leave out choice labels such as 'A)', 'b.', '1-' or 'أ)'.\n"
    "- answer is the full text of the correct choice, copied exactly.\n"
    "- explanation is copied from the input, or an empty string if there is none.\n"
    "- Never write a question or choice that is not in the input."
)

EXAMPLE_INPUT = "Q: Which gas do plants take in? a. Oxygen  b. Carbon dioxide  c. Nitrogen (correct: b) because they use it for photosynthesis"
EXAMPLE_OUTPUT = json.dumps(
    {
        "question": "Which gas do plants take in?",
        "options": ["Oxygen", "Carbon dioxide", "Nitrogen"],
        "answer": "Carbon dioxide",
        "explanation": "because they use it for photosynthesis",
    }
)

MODEL_SCHEMA = {
    "type": "object",
    "properties": {
        "question": {"type": "string"},
        "options": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 10},
        "answer": {"type": "string"},
        "explanation": {"type": "string"},
    },
    "required": ["question", "options", "answer", "explanation"],
}


def ask_model(block, llm):
    reply = llm.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": EXAMPLE_INPUT},
            {"role": "assistant", "content": EXAMPLE_OUTPUT},
            {"role": "user", "content": block},
        ],
        schema=MODEL_SCHEMA,
    )
    data = json.loads(reply)
    question = data["question"].strip()
    options = [str(option).strip() for option in data["options"]]
    if not question or len(options) < 2 or not all(options):
        raise ValueError("the model could not find a question with at least 2 choices")

    # Small models can change words; only accept text that is in the block.
    source = normalize(block)
    for part in [question, *options]:
        if normalize(part) not in source:
            raise ValueError(f"the model changed the text ('{part[:40]}'). Write this question in the usual format")

    correct = find_answer(data["answer"], options)
    if correct is None:
        raise ValueError("could not tell which choice is correct. Add a line like 'Answer: B'")
    poll = {"question": question, "options": options, "correct_option_id": correct}
    explanation = data.get("explanation", "").strip()
    if explanation and normalize(explanation) in source:
        poll["explanation"] = explanation
    return poll


# ---------------------------------------------------------------------------


def run(text, llm):
    blocks = split_questions(text)
    if not blocks:
        raise ValueError("No questions found. Put one question per block, with a blank line between blocks.")
    polls = []
    for number, block in enumerate(blocks, start=1):
        llm.report(f"Question {number} of {len(blocks)}", (number - 1) * 100 // len(blocks))
        try:
            polls.append(parse_block(block) or ask_model(block, llm))
        except (ValueError, KeyError, TypeError) as err:  # json errors are ValueErrors too
            raise ValueError(f"Question {number}: {err}") from None
    return polls
