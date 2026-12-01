"""
Checks on what users upload, done before anything is saved.

The server never runs a user's script: it runs on the user's own PC
(D-11). Here we only check that it is Python and has the entry point the
worker will call, so mistakes show up at upload time, not hours later.
"""

import ast
import re

MAX_SCRIPT_BYTES = 100_000
MAX_INPUT_BYTES = 1_000_000
MAX_QUESTIONS = 500

ENTRY_POINT = "run"


def check_script(code: str) -> list[str]:
    """Return a list of problems; empty means the script is fine."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"Python syntax error on line {e.lineno}: {e.msg}"]

    for node in tree.body:  # top level only, not functions inside classes
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == ENTRY_POINT:
            if isinstance(node, ast.AsyncFunctionDef):
                return ["run must be a normal function, not async."]
            if len(node.args.args) + len(node.args.posonlyargs) < 2:
                return ["run must take two arguments: run(text, llm)."]
            return []
    return ["The script needs a top-level function run(text, llm)."]


def split_questions(text: str) -> list[str]:
    """Questions are separated by one or more blank lines."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [block.strip() for block in blocks if block.strip()]


class InputError(ValueError):
    """The questions can't make a job; the message says why, for the user."""


def count_questions(text: str) -> int:
    """Check quiz input from the website or Telegram; return how many questions."""
    if len(text.encode()) > MAX_INPUT_BYTES:
        raise InputError(f"The text is too long (limit {MAX_INPUT_BYTES // 1000} KB).")
    questions = split_questions(text)
    if not questions:
        raise InputError("No questions found. Leave a blank line between questions.")
    if len(questions) > MAX_QUESTIONS:
        raise InputError(f"Too many questions ({len(questions)}); the limit is {MAX_QUESTIONS}.")
    return len(questions)
