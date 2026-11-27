"""
Checks a quiz script's output before we accept it. The limits are
Telegram's for quiz polls, so anything that passes here can be sent
as-is in M3c.
"""

MAX_POLLS = 500
QUESTION_MAX = 300
OPTION_MAX = 100
OPTIONS_MIN, OPTIONS_MAX = 2, 10
EXPLANATION_MAX = 200


class InvalidOutput(ValueError):
    pass


def clean_polls(output) -> list[dict]:
    """Return the polls in a fixed shape, or raise InvalidOutput saying what is wrong."""
    if not isinstance(output, list) or not output:
        raise InvalidOutput("The script must return a non-empty list of polls.")
    if len(output) > MAX_POLLS:
        raise InvalidOutput(f"The script returned {len(output)} polls; the limit is {MAX_POLLS}.")
    return [_clean_poll(poll, number) for number, poll in enumerate(output, start=1)]


def _clean_poll(poll, number: int) -> dict:
    def fail(problem):
        raise InvalidOutput(f"Poll {number}: {problem}")

    if not isinstance(poll, dict):
        fail("must be a dict with question, options and correct_option_id.")
    question = poll.get("question")
    options = poll.get("options")
    correct = poll.get("correct_option_id")
    explanation = poll.get("explanation") or ""

    if not isinstance(question, str) or not question.strip():
        fail("question is missing.")
    if len(question) > QUESTION_MAX:
        fail(f"question is {len(question)} characters; Telegram allows {QUESTION_MAX}.")
    if not isinstance(options, list) or not OPTIONS_MIN <= len(options) <= OPTIONS_MAX:
        fail(f"needs {OPTIONS_MIN} to {OPTIONS_MAX} options.")
    for option in options:
        if not isinstance(option, str) or not option.strip():
            fail("every option must be non-empty text.")
        if len(option) > OPTION_MAX:
            fail(f"option '{option[:30]}...' is longer than {OPTION_MAX} characters.")
    # bool is a subclass of int in Python, so rule it out explicitly.
    if not isinstance(correct, int) or isinstance(correct, bool) or not 0 <= correct < len(options):
        fail("correct_option_id must be the 0-based index of one of the options.")
    if not isinstance(explanation, str) or len(explanation) > EXPLANATION_MAX:
        fail(f"explanation must be text of at most {EXPLANATION_MAX} characters.")

    cleaned = {"question": question.strip(), "options": [o.strip() for o in options], "correct_option_id": correct}
    if explanation.strip():
        cleaned["explanation"] = explanation.strip()
    return cleaned
