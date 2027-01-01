---
description: Write focused tests for a module, function or bug fix
argument-hint: <target or behavior>
allowed-tools: fs_read, fs_grep, fs_glob, fs_write, test_run
---
Write focused, deterministic tests for: {{args}}

Steps:
1. Read the target code and existing tests to match project style and fixtures.
2. Cover the happy path, boundary conditions and error paths.
3. Mock network, clock or filesystem dependencies where needed; no live calls.
4. Add or update test files, then run the most relevant test command.
5. Report the command you ran and its result.

Keep tests minimal and readable; avoid duplicating existing coverage.
