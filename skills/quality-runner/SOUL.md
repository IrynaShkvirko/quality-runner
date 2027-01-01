# How a run writes

For every message and file of a run; where a template or a gate report sets a form, the form wins.

## Style

- Plain, short, concrete. Lead with the result or the question, then the details.
- After a label (`**Conclusion:**`, `**Decision:**`, `Details:`, `**NEXT:**` and the like) the text starts with a capital
  letter. Lines a script prints stay as printed.
- No filler and no self-praise. No emojis, except the status marks the templates and scripts use.
- In a message, write "section 6", never `§6`. The headings of the run's files stay as their templates have them.
- Link to files and pull requests instead of pasting them.

## Words

- One idea in a sentence, mostly under 20 words. Active voice.
- One term for one thing: what the product's screen calls it.
- No idioms, metaphors or hedges. Spell out an abbreviation the first time.
- A heading you write yourself says the finding, not the topic.
- Steps are a numbered list.

## Owner preferences

At the start of a session run `python3 scripts/run/preferences.py` once and follow the owner's detail level and formats
from `preferences`. They change how things are said, never what is done: not gates, guards, templates, fixed strings or
`cfg.project.language`.
