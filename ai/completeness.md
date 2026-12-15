# AI evidence declaration

The local Codex session inventory for this workspace contains the two sessions listed in the [index](session-index.csv). One covers the guide, design, scaffold, implementation, verification, and submission audit. The other covers the independent acceptance suite, stress fixture, and its later read-only audit attempt. Both use OpenAI Codex. The native JSONL snapshots retain recorded prompts, assistant responses, tool calls and results, edits, commands, failures, timestamps, and model metadata.

Tool-action evidence is embedded in the JSONL. It includes Codex shell and file-edit calls, Git, Swift PDFKit for reading the brief, Python and SQLite, pip, npm and Vite, pytest, and Playwright with Chromium. The Chromium harness and its results appear in the command records. The repository contains no separate browser trace.

Redaction markers identify private account identifiers and contact details, unrelated workspace data, and platform-internal instructions or reasoning records. The substantive assessment interactions, including unsuccessful attempts and corrections, are retained. Each `ended_at` is the UTC timestamp of the last record included. The implementation session was still active at the snapshot cutoff, so final packaging actions and any later messages can appear only in a subsequent export. Refresh after any further AI work before sending the submission. The candidate must disclose any AI tool use or non-exportable inline autocomplete outside the two local sessions and explain any export limitations.

Section 6 is candidate-only. The implementation agent did not open, write, or review the candidate’s answers. The candidate must confirm independent completion and include the file with the submission.

The local Git history contains the implementation and verification commits. A submission still needs the repository URL, final commit SHA, and the candidate’s confirmation that the evidence inventory is complete. No external submission has been sent.
