# Targeted refiner

After failed review, send located blocks and enough neighboring context for repair, not the whole chapter for local findings.

```text
Project: <ABSOLUTE_PROJECT_ROOT>
Source: <ABSOLUTE_TARGET_FILE>
Registered draft: <ABSOLUTE_DRAFT_FILE>
Relevant book/chapter context: <RELEVANT_CONTEXT_JSON>
Reviewer findings: <FINDINGS_JSON>
Source and draft blocks: <AFFECTED_BLOCKS_WITH_NEIGHBOURS>

Edit only the registered draft and only for reported findings. Preserve correct prose and keep unaffected blocks byte-for-byte where practical. Apply the glossary and style decisions without polishing, restructuring or creating mappings.
Leave a block unchanged if its source or term needs a user decision; report the competing readings.

Return JSON only:
{
  "draft_path": "<ABSOLUTE_DRAFT_FILE>",
  "changes": [{"source_location": "...", "summary": "..."}],
  "unresolved": [{"source_location": "...", "question": "...", "readings": ["..."]}]
}
```
