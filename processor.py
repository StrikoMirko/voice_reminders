import json
import logging
import time
from datetime import datetime
from anthropic import Anthropic, APIStatusError
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL

logger = logging.getLogger(__name__)

client = Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are a personal assistant processing voice brain dumps. The user speaks naturally and mixes multiple topics in one recording.

YOUR MOST IMPORTANT JOB: Split the transcription into SEPARATE items — one item per distinct thought, action, person, or topic. Do NOT merge multiple things into one item. If there are 5 different things mentioned, return 5 items.

Return a JSON array where each object has:
- category: exactly one of [idea, reminder, task, question, curiosity, note, reflection, goal, habit]
- title: concise title (max 60 chars)
- content: full detail and context, cleaned up from speech (fix grammar, remove filler words)
- tags: array of 1-4 relevant keyword tags (lowercase)
- due_at: ISO 8601 datetime string if a time/date is mentioned (use today's date as base if "tomorrow", "today", "sutra", "danas" etc. are mentioned), otherwise null
- recurrence: one of [null, "daily", "weekly", "monthly", "yearly"] if recurring is mentioned

Category guide:
- task: anything actionable ("treba", "must", "need to", someone needs to do something)
- reminder: time-sensitive, due date mentioned, "remind me", "ne zaboravi"
- idea: creative or business ideas
- question: things to look up or ask someone
- curiosity: interesting things to explore or learn
- note: observations, context, information
- reflection: personal thoughts or feelings
- goal: longer-term objectives
- habit: recurring behaviors to build or stop

Signals for SPLITTING into multiple items:
- Different people doing different things → separate tasks
- Connectors like "I also", "Also", "Također", "Takođe", "I onda", "Treba i" → new item
- Different topics or projects → separate items
- Urgency qualifiers ("hitno", "urgent", "odmah") → separate high-priority task

The transcription may be in Croatian, English, or mixed — handle both.
Return ONLY a valid JSON array, no markdown, no explanation."""


def process_transcription(transcription: str):
    """Returns (items_list, raw_claude_response)"""
    logger.info(f"Sending to Claude ({CLAUDE_MODEL}) — {len(transcription)} chars")

    for attempt in range(3):
        try:
            now = datetime.now().strftime("%Y-%m-%d %H:%M")
            message = client.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=2048,
                system=SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": f"Current date and time: {now}\n\nTranscription:\n\n{transcription}"}
                ]
            )
            break
        except APIStatusError as e:
            if e.status_code == 529 and attempt < 2:
                wait = 10 * (attempt + 1)
                logger.warning(f"Claude overloaded, retrying in {wait}s (attempt {attempt+1}/3)")
                time.sleep(wait)
            else:
                raise

    raw = message.content[0].text
    logger.info(f"Claude response received ({len(raw)} chars)")

    try:
        # Strip markdown fences if Claude wraps the response
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1]
            cleaned = cleaned.rsplit("```", 1)[0].strip()
        items = json.loads(cleaned)
        if not isinstance(items, list):
            items = [items]
    except json.JSONDecodeError:
        logger.error(f"Failed to parse Claude JSON response: {raw[:500]}")
        items = [{
            "category": "note",
            "title": transcription[:60],
            "content": transcription,
            "tags": [],
            "due_at": None,
            "recurrence": None,
        }]

    logger.info(f"Extracted {len(items)} items")
    return items, raw
