"""
Sample chat summary script. Pick it on the local summary page, or copy it
and change the prompts to fit your chats. It runs only on your PC; the
chat and the summary never leave it.

Your PC worker calls run(chat, llm):
- chat.goal:     what you want from the chat, in your words.
- chat.messages: every message, oldest first (sender, time, text, kind).
- chat.chunks:   the messages as chunks of text, in order.
- chat.search(query, k=8): the k chunks closest in meaning to the query.
- llm.chat(messages, schema=None): the local model's reply as a string;
  with a JSON schema the reply is forced to match it.
- llm.report(message, progress_pct=None): a progress line on the page.

run returns the summary as Markdown text.

How it works (retrieve, then map-reduce):
1. Retrieve: ask search for the chunks that best match the goal. A long
   chat has far more text than the model can read at once.
2. Map: the model reads each of those chunks, in time order, and writes
   down only the notes that serve the goal (strict JSON).
3. Reduce: the model turns all the notes into one summary, in the
   language of the goal.
"""

import json

MAX_CHUNKS = 12  # how many parts of the chat the model reads closely
MAX_NOTES = 8  # per part; keeps each answer well inside its token budget

NOTES_SCHEMA = {
    "type": "object",
    "properties": {"notes": {"type": "array", "maxItems": MAX_NOTES, "items": {"type": "string"}}},
    "required": ["notes"],
    "additionalProperties": False,
}

MAP_PROMPT = """You read one part of a chat for a user who has a goal.
Write short notes with only the facts from this part that help the goal:
decisions, dates, deadlines, numbers, names, open questions.
At most 8 notes, each one short sentence. Do not copy whole messages.
Keep who said what when it matters. Skip greetings and small talk.
Lines marked (chat event), (deleted a message) or (sent ...) are part of
what happened; mention them only if they matter for the goal.
A (sent ...) line means a voice message, photo, video or file was sent, but
you cannot hear or see it. Never guess or invent what it said or showed.
Note only that it was sent, by whom and when, plus its caption if any.
Only write facts the messages state; do not draw conclusions about
feelings or intentions that nobody wrote.
If nothing in this part helps the goal, return an empty list.
Write the notes in the same language as the goal."""

REDUCE_PROMPT = """You write a summary of a chat for a user, from notes taken
in time order. Answer the user's goal directly first, then the supporting
points as a short Markdown list. Keep dates, numbers and names exact.
Say plainly when the chat does not answer part of the goal; never guess.
Do not add anything that is not in the notes. The notes cannot know what
a voice message, photo or file contained; never state its content.
Write in the same language as the goal."""


def run(chat, llm):
    relevant = chat.search(chat.goal, k=MAX_CHUNKS)
    relevant.sort(key=lambda chunk: chunk.first)  # back to time order

    notes = []
    for i, chunk in enumerate(relevant, start=1):
        llm.report(f"Reading part {i} of {len(relevant)}.", 30 + 60 * i // len(relevant))
        reply = llm.chat(
            [
                {"role": "system", "content": MAP_PROMPT},
                {"role": "user", "content": f"Goal: {chat.goal}\n\nChat part:\n{chunk.text}"},
            ],
            schema=NOTES_SCHEMA,
            max_tokens=1024,  # Arabic takes more tokens per word than English
        )
        try:
            notes += json.loads(reply)["notes"]
        except json.JSONDecodeError:
            # The answer ran past max_tokens and was cut off. Skip this part,
            # say so, and keep the rest of the summary.
            llm.report(f"Part {i} was skipped: the model's notes were cut off.")

    if not notes:
        return "The chat has nothing about this goal."

    llm.report("Writing the summary.", 95)
    return llm.chat(
        [
            {"role": "system", "content": REDUCE_PROMPT},
            {"role": "user", "content": f"Goal: {chat.goal}\n\nNotes:\n" + "\n".join(f"- {n}" for n in notes)},
        ],
        max_tokens=1024,
    )
