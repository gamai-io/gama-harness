# GAMA Code — VS Code extension (v0.3)

Plain JavaScript VS Code client for a local GAMA harness. No build step, no npm dependencies, no webview.

## Status

Local-only. **Not published** to the VS Code Marketplace or any other registry. No publish scripts are included.

## Setup

1. Open this folder (`packaging/vscode-extension/`) in VS Code and press `F5` to run the Extension Development Host, **or** copy/symlink the folder into `~/.vscode/extensions/gamacode-local`.
2. Ensure the GAMA harness is running locally (default `http://127.0.0.1:7125`).
3. Run command **GAMA: Set Token** (`gamacode.setToken`) and paste the harness `X-Token`. The token is stored in VS Code `SecretStorage` (`context.secrets`), not in settings or plain text. Run the command with an empty value to clear it.
4. Run **GAMA: Chat** (`gamacode.chat`) and type a message. The reply streams into the **GAMA Code** output channel from `POST /chat_stream` (SSE events `delta`, `status`, `error`, `done`, plus concise read-only summaries for `diff`, `edit_pending`, `tool_use` and `tool_result`). Summaries are bounded text lines (for example `[diff] <path> +N -M`, `[pending edit] <path> ...`, `[tool] <name>`, `[tool result] <name> ok|failed`); raw diff content and tokens are not printed. Other structured events (`meta`, `init`, etc.) are ignored.
5. Use **GAMA: Stop** (`gamacode.stop`) to cancel the active stream and send `POST /stop` with `{ "sid": "<session>" }`.
6. Use **GAMA: Status** (`gamacode.status`) to query `GET /health` and `GET /session?sid=<session>`.
7. **GAMA: Ask About Selection** (`gamacode.askSelection`, also in the editor context menu when text is selected) prompts for a question and sends it to `/chat_stream` together with the active selection (or the whole file if nothing is selected), its path and language. Context is bounded to ~20,000 characters and marked as truncated when cut. Read-only: nothing is edited.
8. **GAMA: New Session** (`gamacode.newSession`) generates a fresh session id in `workspaceState` (a non-empty `gamacode.sessionId` setting still takes precedence, and a warning says so).
9. **GAMA: Set Permission Mode** (`gamacode.permissionMode`) offers `plan`, `ask`, `acceptEdits`, `yolo`, `default` and sends `POST /permissions/mode` with `{ "sid", "mode" }`.
10. **GAMA: Open Web UI** (`gamacode.openUi`) opens `<harnessUrl origin>/ui` in your external browser. No token is placed in the URL.
11. **GAMA: Test Connection** (`gamacode.testConnection`) runs `GET /health` and `GET /session?sid=<session>` and shows a concise status with the harness version/build when `/health` reports them. Same token-safety rules as every other request (https or loopback only, same-origin redirects only).
12. **Status bar item**: shows `GAMA` plus connection state/version. It starts as "not tested" and is refreshed only by **Status** and **Test Connection** (no polling); clicking it runs Test Connection.
13. **GAMA: Explain Selection** (`gamacode.explainSelection`) and **GAMA: Find Bugs in Selection** (`gamacode.findBugsSelection`) send a fixed prompt ("Explain the selected code..." / "Review the selection for bugs...") with the same bounded (~20,000 chars) selection context as Ask About Selection. Both are in the editor context menu when text is selected. Read-only: no edits are applied.

## Settings

| Setting | Default | Purpose |
| --- | --- | --- |
| `gamacode.harnessUrl` | `http://127.0.0.1:7125` | Base URL of the harness. |
| `gamacode.verifyTls` | `true` | TLS certificate verification for `https://` URLs. |
| `gamacode.timeoutSec` | `600` | Request timeout in seconds. |
| `gamacode.sessionId` | `""` | Optional fixed session id. When empty, a session id is generated and stored per workspace in `workspaceState`. |

## Security / token safety

- The token is sent only in the `X-Token` header, read from VS Code `SecretStorage`.
- The extension **refuses to send a token over plain `http://` to a non-loopback host**. Only `localhost`, `127.0.0.1` and `::1` are accepted over `http://`; any other host requires `https://`.
- Redirects are handled manually. Same-origin redirects (same scheme, host and port) are followed up to 3 hops; cross-origin redirects are rejected.
- For `https://`, `rejectUnauthorized` follows `gamacode.verifyTls` and defaults to `true`.
- No hardcoded tokens, no `eval`, no diff apply/reject logic, no automatic file edits, and no approval UI. The extension itself applies no edits — it only reads chat output and displays concise read-only SSE summaries (`diff`, `edit_pending`, `tool_use`, `tool_result`).
- Note that `gamacode.permissionMode` can set the harness session to `acceptEdits` or `yolo`; once set, the server may edit workspace files during a chat turn. The extension only displays summaries, and approvals / `/approve` must be handled in the web UI (a turn blocked on approval may appear stalled until timeout).

## Local packaging

Build a local `.vsix` for sideloading with the pure-stdlib packager (no npm, no `vsce`):

```bash
python3 scripts/package_vscode.py --out /tmp/gamacode-vscode-0.3.0.vsix   # default: dist/gamacode-vscode-0.3.0.vsix
python3 scripts/package_vscode.py --check /tmp/gamacode-vscode-0.3.0.vsix # validate an existing VSIX
python3 scripts/package_vscode.py --version                               # print extension version
code --install-extension /tmp/gamacode-vscode-0.3.0.vsix
```

The package is **not published to the Marketplace**; do not publish it. The script only builds a local zip.

## License

Apache-2.0 (see `LICENSE`).
