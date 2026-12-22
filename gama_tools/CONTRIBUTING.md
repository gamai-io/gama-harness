# Contributing tools

- Put tool implementations in `gama_tools/<domain>.py`.
- Keep dependencies optional/guarded; do not add hardcoded credentials, paths, or vendor-specific endpoints.
- Validate inputs and return a JSON-serializable `{"ok": bool, ...}` result.
- Add tests and document any new environment variables in `.env.example`.
