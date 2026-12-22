# Changelog

## 1.62.85 — public release preparation

- Apache-2.0 license for the public release copy.
- Removed personal/internal defaults, credentials, private hosts, and operator-specific integrations from the public tree.
- English documentation, configuration examples, and UI.
- Safe defaults for self-hosted deployments (external profile, token auth, loopback binding, BYOK provider configuration).
- BYOK settings UI: Settings -> AI provider & API key with presets (OpenAI, OpenRouter, DeepSeek, Groq, Mistral, Together AI, local Ollama, Custom OpenAI-compatible), connection test, secure `providers.json` storage (keys never returned to the UI), and onboarding banner.
- Self-contained desktop installers (no system Python required): Windows Inno Setup `.exe`, Linux `.deb` + `.tar.gz` installer, macOS `.pkg` + `.dmg` (arm64 and x64), built by the Desktop Installers workflow with PyInstaller bundles.
- English onboarding/error messages and main deployment token accepted alongside multi-token auth.
