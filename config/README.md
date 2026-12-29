# Configuration examples

- Copy `providers.example.json` to `providers.json` in the runtime directory and fill in your own endpoints/keys/models.
- Keep secrets in environment variables or a mode-600 file; never commit them.
- The example uses placeholders only.
- Native provider APIs are opt-in per provider via `"api": "anthropic"` (Anthropic Messages API, base such as `https://api.anthropic.com`) or `"api": "gemini"` (Gemini generateContent, base such as `https://generativelanguage.googleapis.com`). Providers without `api` keep the OpenAI-compatible `/chat/completions` path. Keys are sent in `x-api-key` / `x-goog-api-key` headers, never in URLs.
