---
description: Explain a file, function or error in plain language
argument-hint: <file, symbol or question>
allowed-tools: fs_read, fs_grep, fs_glob
---
Explain the following target in plain language: {{args}}

Read the relevant files first, then cover:
- what it does and why it exists
- how data flows through it
- key edge cases and failure modes
- a short example or call site if one exists

Keep the explanation concise and cite file paths and line numbers you inspected.
