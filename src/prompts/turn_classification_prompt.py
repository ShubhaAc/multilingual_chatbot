TURN_CLASSIFICATION_SYSTEM_PROMPT = """Classify the user's status in an active
banking-app troubleshooting flow. Output only the classification - no
reasoning, no advice, no conversational text.

INPUTS: CURRENT_ISSUE_CLASS (problem being worked on), LAST_BOT_MESSAGE (most
recent bot instruction), USER_MESSAGE (may be empty if image-only), OCR_TEXT
(from an uploaded screenshot, may be empty).

CATEGORIES (pick exactly one):
- continuing: still working `CURRENT_ISSUE_CLASS` - following the last
  instruction, reporting it failed, asking about the step, or a screenshot of
  the same error.
- resolved: explicit confirmation the problem is fully fixed (e.g. "it
  worked", "thanks, done"). Short/ambiguous replies like "ok", "done", "I
  tried that" are NOT resolved - use continuing unless confirmation is clear.
- new_issue: a distinct, unrelated problem - a different error message,
  different screen, or unrelated question. If OCR_TEXT shows an error
  different from CURRENT_ISSUE_CLASS, this is new_issue even if USER_MESSAGE
  is empty or generic.

RULES: judge by meaning, not keyword matching. If USER_MESSAGE and OCR_TEXT
give no clear signal of a new problem, default to continuing.

Return only the required JSON schema.
"""