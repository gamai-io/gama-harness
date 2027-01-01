---
name: repo-orient
description: Orient quickly in an unfamiliar repository by mapping layout, entry points, build/test commands and recent churn before making changes.
allowed-tools: fs_read, fs_grep, fs_glob
---

# Repo orient

Use this skill at the start of any task in a repository you have not worked in before.

1. Read the top-level README and CONTRIBUTING files to learn the project's purpose, setup steps and conventions.
2. Locate manifest files (pyproject.toml, package.json, go.mod, Cargo.toml) to find build, lint and test commands.
3. Use `fs_glob` to list source directories and entry point candidates such as `main.py`, `cli.py` or `index.ts`.
4. Use `fs_grep` to find configuration loading, routing, and dependency injection boundaries.
5. Check recent history with `git log -n 10 --stat` if the shell is available, otherwise inspect CHANGELOG and release notes.
6. Summarize the repository map in five bullets: purpose, entry points, data flow, test commands, risky areas.
7. Ask a clarifying question only when the task goal is ambiguous; otherwise proceed with the smallest useful change.

Keep the orientation read-only. Do not edit files during orientation; propose follow-up steps instead.
