# GAMACODE / GAMA Harness — nezavisna ocjena proizvoda

**Datum:** 2027-01-01  
**Ocjena:** nezavisni agentski recenzent (read-only) + tehnički snapshot repoa  
**Verzija / stanje:** javni release **2.18.5**; `main` HEAD `6e36d71` (slice 4 + runtime fixes); live buildovi: canonical `eda2244d83a4edde`, owner/8433/7150 `965be62a822ab1f1`  
**Napomena:** nezavisna ocjena je rađena nad `main` HEAD `6e36d71` (stabilni build `2.18.5`). Neposredno nakon ocjene završen je slice 5 (55 fastpath modula u `gama_core/fastpath/`, 1019 parity scenarija, full pytest **16.100 passed / 53 skipped**, security CLEAN), pa je broj testova u ovoj ocjeni 15.943 relevantan za stanje prije slice 5; zaključci o proizvodu i P0/P1 gapovima se ne mijenjaju.

---

## 1. Šta je proizvod i kome je namijenjen

**GAMACODE (GAMA Harness)** je samohostovani, single-tenant, BYOK AI agent za kodiranje i opći rad u jednom lokalnom Python procesu, sa web UI/PWA, katalogom od 66 alata, MCP/ACP mostovima, subagentima, lokalnom memorijom, permisijama i desktop/pip/Docker distribucijom.

Namijenjen je tehničkom korisniku/operatoru koji želi lokalnu kontrolu, vlastite API ključeve (uključujući lokalne modele), web workbench i širok alatni set; sekundarno firmama koje žele privatnu/air-gapped instalaciju. Nije za netehnički ili multi-tenant hostile hosting.

---

## 2. Ocjena 1–10

| Dimenzija | Ocjena | Kratko obrazloženje |
|---|---:|---|
| Funkcionalna širina | **8** | 66 javnih alata, 18 provider preseta + OpenAI-compatible/lokalni, files/shell/git/test/LSP/web/vision/docs/memory/subagents/MCP/ACP/hooks/skills/plugins, web UI/PWA, TUI, VS Code klijent, checkpoint/rewind/fork. Ostaju rupe: dio moći (SQL/mail/CUA) je van javnog builda ili traži vanjske servise. |
| Kvalitet koda / arhitektura | **4** | `gama_harness.py` je **60.402 linije** (2,93 MB); 687 root `gama_*.py` (115 shimova na `main`; 170 sa slice 5 WIP); `gama_core/` 181 py fajl. Interni moduli su slice-ovi koji primaju `harness` namespace, ne stabilan plugin API. Nema ruff/mypy configa u `pyproject.toml`. |
| Pouzdanost / dokazi / testovi | **6** | 591 test fajl / 12.217 `def test_` / 27.207 asserta / 147.336 linija testova; zadnji full pytest na `main`: **15.943 passed, 53 skipped** (+5 subtests). CI pokriva compile, security scan, pytest, packaging, clean-install, Docker, Windows installer. Benchmark: 12 sintetičkih Python taskova, 12/12 (DeepSeek Flash, 2.18.5, 255,8 s). Nema javnog SWE-bench/Terminal-Bench dokaza. |
| Sigurnost / permisije / sandbox | **6** | Token auth, loopback external profil, RBAC/OIDC, permission modes `plan/ask/acceptEdits/yolo` (default `acceptEdits`), `permissions.json`, fail-closed hooks, secret redaction, CSP, non-root Docker. Sandbox je opt-in (bwrap/srt) i nema ga na Windows/macOS; single-tenant bez interactive SSO/IdP. |
| UX / UI / TUI / IDE | **6** | Bogat web UI/PWA (bs/en, streaming, reasoning panel, diff, sesije, approvals, mobile), TUI `gama_tui.py` (2.017 linija), VS Code ekstenzija read-only i **neobjavljena**. Nema JetBrains/Cursor ekstenzije ni ARM macOS native builda. |
| Ekosistem (MCP/plugins/skills/agents) | **7** | MCP klijent/gateway + remote Streamable HTTP (opt-in), OAuth 2.1 PKCE, scopes, resources/prompts/skills browser, `gama-dsc-mcp` stdio server, ACP bridge, hooks, plugin SDK/CLI, skills discovery (uključujući `.codex/.opencode`), custom agenti, `subagent_batch`. Nema marketplace-a ni starter biblioteke. |
| Dokumentacija | **6** | README, 16 docs fajlova, detaljan CHANGELOG i SECURITY; iskren positioning. Arhitektura je tanka (19 linija), API/CLI/TOOLS/UPGRADE kratki, a brojevi testova u CHANGELOG-u (1.106) nisu usklađeni sa stvarnim (15.943) — direktan dokaz da treba jedinstven izvor istine. |
| Distribucija / adoption | **5** | PyPI paket, 21 console script, Win/Linux/macOS instalateri, Docker/compose, systemd, CI buildovi. macOS build nije potpisan, nema ARM native, PyPI publish korak nije u repo workflow-u, VS Code nije objavljen, Zenodo arhiva zaostaje (1.62.86), adoption je praktično nula. |
| Komercijalna spremnost | **4** | Free build je pun i Apache-2.0; Pro/Enterprise su usluge po dogovoru bez billing/entitlement/managed SSO/SLA automatizacije. Beta status, jedan maintainer, single-tenant. |

**Ukupna ocjena: 5,8 / 10 (~6/10)** — inženjerski impresivan i širok proizvod, ali još nezreo za javni beta release.

---

## 3. Najveće prednosti

1. **Stvarna širina alata** — 66 alata u javnom katalogu: files/shell/git/test/LSP/web/docs/memory/subagents/MCP/ACP, bez lažnog marketinga.
2. **Iskrena komunikacija** — README i COMPARISON jasno kažu da je benchmark smoke test, da nema javnih SWE-bench rezultata i gdje su ograničenja.
3. **Ozbiljna sigurnosna osnova za single-tenant** — RBAC, offline OIDC/JWT, permission profiles i rule engine, fail-closed hooks, secret redaction, CSP, non-root Docker + secret scan, symlink-safe upisi.
4. **Test volume i CI disciplina** — 591 test fajl, 12.217 test funkcija, CI kroz compile/security/packaging/clean-install/Docker/Windows installer; 15.943 passed na zadnjem full runu.
5. **Distribucijska matrica** — pip, Win/Linux/macOS instalateri, Docker, systemd, build skripte i smoke testovi.
6. **Ekosistemska spremnost** — MCP (client + server + OAuth/scopes), ACP, hooks, plugin SDK, skills, subagent batch, i opt-in Claude/Codex/OpenCode konfiguracijska kompatibilnost.
7. **Praktičan web workbench** — PWA, bs/en, streaming, sesije, rewind/fork/export, checkpoint, plan/todo, approvals, diff.

---

## 4. Šta fali / blokeri

### P0 — blokira javni beta i ozbiljniju evaluaciju

1. **Monolit od 60.402 linije + refactor u toku.** `gama_harness.py` je i dalje ogroman; interni moduli nisu stabilan ugovor, a slice 5 je bio nezavršen u radnom stablu u trenutku nezavisne ocjene. Rizik regresija i otežan review/doprinosi.
2. **Nema nezavisnog dokaza kvaliteta kodiranja za 2.18.5.** 12 sintetičkih taskova / jedan model / jedan run nije SWE-bench/Terminal-Bench dokaz; ne može se tvrditi paritet sa OpenCode, Aider, Claude Code, Codex. **Istorijski kontekst:** interni izvještaj od 18.12.2026 (v1.62.39, van ovog repo-a i van javne nezavisne provjere) navodi starije SWE-bench valid16 no-net **12/16**, Aider polyglot **30/34** i Terminal-Bench 2.0 pinned-20 GAMA Pro **13/20, 14/20, 13/20**; ti rezultati nisu za trenutni 2.18.5 build niti su javni leaderboard dokaz, pa P0 ostaje dok se ne objavi svjež, ponovljiv multi-model eval na trenutnoj verziji.
3. **Nekonzistentan dokaz u dokumentaciji.** CHANGELOG za 2.18.5 navodi 1.106 testova, a stvarni full pytest je 15.943 passed / 53 skipped. Za proizvod koji se prodaje kroz „evidence gate” ovo ruši povjerenje — mora jedan izvor istine.
4. **Sandbox nije default i nema ga na Win/macOS.** Default `acceptEdits` + neograničen filesystem (van secrets) je preširoko za nesvjesnog korisnika; shell je izolovan samo ako je `bwrap`/`srt` prisutan ili `GAMA_REQUIRE_SANDBOX=1`.

### P1 — ozbiljno za konkurentnost

5. **IDE prisustvo slabo:** VS Code ekstenzija je read-only, `private: true`, v0.3.0, neobjavljena; nema JetBrains/Cursor ekstenzije.
6. **macOS build nepotpisan i x64-only** (Rosetta), nema ARM native; nema Homebrew/npm.
7. **Release/PyPI automatika nije u repo workflow-u** (samo GitHub Release build); auto-update kanal (`gamai.io/update.json`) nije nezavisno provjeren; Zenodo zaostaje.
8. **Kvalitet testova je neujednačen:** 423 `test_*_module.py` su uglavnom offline fake/mock karakterizacije iz refactoringa; Playwright E2E nije u CI-ju; nagli rast testova prati refactor, ne dugoročnu stabilnost.
9. **Arhitektonska dokumentacija je tanka:** 19 linija, bez request lifecycle dijagrama, extension ugovora, threat boundary-ja i deployment topologije.
10. **Ekosistem je feature-complete, ali ne community-complete:** nema marketplace-a, starter skills/agents/plugin primjera, 3 markdown komande u `commands/`.

### P2 — poboljšanja

11. Zenodo arhiva zaostaje (1.62.86 vs 2.18.5); README/CHANGELOG brojevi se moraju sinhronizovati.
12. Owner/privatni modovi (263/363 alata) nisu u javnom build-u — komercijalno nejasno pozicioniranje „free je pun, ali najjači modovi su privatni”.
13. Single maintainer, 1 GitHub star (po vlastitom COMPARISON-u), minimalan SUPPORT/UPGRADE sadržaj.
14. Nema multi-tenant izolacije, interactive SSO, managed policy — enterprise minus.

---

## 5. Šta konkretno fali za konkurenciju

- **Claude Code / Codex:** nemamo model uključen u cijenu (BYOK je prednost i teret), zreo TUI, OS sandbox na Win/macOS, enterprise SSO/policy/audit iz kutije, GitHub App/PR workflow, dokazan SWE-bench kvalitet, masovan ekosistem.
- **OpenCode:** slična širina providera/MCP-a, ali OpenCode ima fokusiran mali CLI/TUI i lakšu distribuciju; GAMACODE ima jači web UI, ali teži monolit i slabiji terminal/IDE.
- **Aider:** javni benchmark rezultati i brz, predvidiv git-native tok; GAMACODE ima 12 sintetičkih taskova i preširok alatni set (SQL/mail/CUA) koji smanjuje predvidivost.
- **Cline:** duboka VS Code integracija sa write/apply diff, terminalom, browserom i marketplace-om; GAMACODE VS Code je read-only i neobjavljen.
- **Zajednički nedostaci:** nema javnog multi-model eval seta, potpisanih macOS buildova, ARM native builda, PyPI publish automatike u repo workflow-ima, zajednice, jasnog performansnog profila na velikim repoima.

---

## 6. Stanje i gdje je šta

| Oblast | Lokacija |
|---|---|
| Monolit | `gama_harness.py` (60.402 linije) |
| Root moduli / shimovi | `gama_*.py` (687 fajlova na `main`; 115 shimova) |
| Konsolidovani paketi | `gama_core/` — parsers (12), utils (14), security (7), storage (12), text (18), runtime (22), media (8), validation (14), integrations (8) = 115 implementacija; `gama_core/fastpath/` (55 WIP u slice 5) |
| Agent loop / tool registry | `gama_agent/` (loop, context, permissions, verification), `gama_tools/` (registry, doc, math), `gama_dsc/` (decision + `gama-dsc-mcp`) |
| Testovi | `gama_dsc/tests/` — 591 fajl, 12.217 test funkcija; `pyproject.toml` `testpaths = ["gama_dsc/tests"]` |
| Benchmark | `benchmarks/gamacode_bench.py`, `benchmarks/tasks.json` (12 taskova), `benchmarks/results/` (9/9 i 12/12) |
| Packaging | `packaging/` (Dockerfile, compose, installer, systemd, `build_desktop.py`, `test_packaging.sh`), `packaging/{linux,macos,windows}/`, `packaging/vscode-extension/` (read-only, private, v0.3.0) |
| UI / TUI | `ui/` (`app.js` 16.980 linija, PWA `manifest.json`/`sw.js`, i18n, xterm vendor), `gama_tui.py` (2.017 linija) |
| Ekstenzije | `gama_plugin_sdk.py`, `gama_plugin_cli.py`, `gama_mcp_*.py` (`native`, `stdio`, `oauth`, `scopes`, `compat`), `gama_acp.py`, `gama_hooks.py`, `gama_skillmem.py`, `commands/*.md` |
| Dokumentacija | `README.md`, `docs/` (16 fajla: ARCHITECTURE, COMPARISON, API, CLI, PERMISSION_ENFORCEMENT, TOOLS, INSTALL, QUICKSTART, BENCHMARKS, SUPPORT, UPGRADE…), `CHANGELOG.md`, `SECURITY.md` |
| Live servisi | `http://127.0.0.1:7125/health` (canonical), `:8433`, tailnet `:7150` — svi `ok:true`, `ver:2.18.5` |

---

## 7. Top 7 prioriteta za sljedećih 30 dana

1. **Zamrznuti feature-e i stabilizovati `main`:** commit/revert slice 5, zelen CI, jedinstven izvor istine za broj testova u README/ARCHITECTURE/COMPARISON/CHANGELOG; dodati ruff/mypy minimalne provjere.
2. **Dokazati kvalitet spolja:** SWE-bench-lite / Terminal-Bench / multi-repo eval na 2–3 modela, više seedova, uporediti sa OpenCode/Aider na istim taskovima; 12-task smoke zadržati kao regresiju.
3. **Sigurnost kao default:** sandbox/izolacija i na Win/macOS (ili first-run upozorenje + workspace-scoped default), `ask` za izmjene van workspace-a, fail-closed approvals za headless/background, threat model dokument, sandbox E2E u CI.
4. **IDE i UX:** objaviti VS Code ekstenziju (Marketplace/OpenVSX) sa write/apply diff, diagnostics, test output, streaming; JetBrains/ACP editor integracija; TUI paritet; Playwright E2E u CI.
5. **Distribucija i release automatika:** PyPI trusted publishing, code-sign/notarize macOS, ARM native, Homebrew/npm wrapper, verifikovan update kanal + SHA256, Zenodo deposit za svaki release.
6. **Dokumentacija i onboarding:** pravi ARCHITECTURE.md (request lifecycle, moduli, data flow, extension ugovori, granice povjerenja), auto API reference, benchmark metodologija, troubleshooting/migration, „first 10 minutes“ tutorijal.
7. **Ekosistem i komercijalni minimalac:** starter skills/agents/commands i plugin primjeri, MCP cookbook, CONTRIBUTING sa good-first-issues, javni roadmap; billing/entitlement/managed SSO tek nakon dokaza kvaliteta.

---

## 8. Šta će biti — kratka prognoza

- **Ako se zatvore P0 (monolit/refactor stabilizacija, javni eval dokaz, dokumentacioni dokaz, default sandbox):** GAMACODE prelazi iz „impresivnog internog harnessa” u **ozbiljnu self-hosted alternativu** za tehničke korisnike i firme koje žele privatnu instalaciju; tada je javni beta release realan.
- **Ako se nastavi samo širenje funkcija bez P0:** ostaje bogat, ali teško održiv monolit sa slabim adoption-om (1 star) i neprovjerenim kvalitetom — rizik da ga koriste samo autor i uski krug.
- **30 dana:** stabilizacija + eval dokaz + sandbox/IDE minimum = **kandidat za javni beta**.
- **90 dana:** potpisani buildovi, PyPI automatika, IDE/ekosistem starter, onboarding dokumentacija = **konkurentan open-source proizvod** u niši self-hosted/BYOK agenta.

---

## 9. Verdikt

**INTERNAL / rani ograničeni beta — nije još spreman za javni beta release.**

Razlozi: monolit od 60k linija sa refactorom koji je u toku, nema nezavisnog dokaza kvaliteta kodiranja, dokumentovani test dokaz je u konfliktu (1.106 vs 15.943), sandbox nije podrazumjevan na Win/macOS, IDE integracija je read-only i neobjavljena, macOS build je nepotpisan, adoption je praktično nula. Proizvod je funkcionalno impresivan i iznad mnogih open-source alternativa po širini i iskrenosti dokumentacije, ali za javni beta mora prvo zatvoriti P0 stavke.

---

## Status addendum (2027-01-01, after refactor batches)

Ovaj dodatak bilježi trenutno stanje nakon refactor batch-eva; originalna procjena iznad ostaje historijski snapshot (HEAD 6e36d71, 15.943 passed / 53 skipped u trenutku procjene, tadašnji monolit od ~60k linija).

- **Monolit:** sada 5.065 linija (kumulativno smanjenje od ~97.958 linija); 81 static literal konstanta je u `gama_core/runtime/static_data.py`, TOOLS katalog u `gama_core/tools/tool_catalog.py`, 91 regex konstanta u `gama_core/runtime/static_patterns.py`, 805 top-level runtime state/constant inicijalizacija u `gama_core/runtime/harness_state.py`, kasne tool/FS/sandbox/opcionalne wiring inicijalizacije u `gama_core/tools/tool_catalog_late.py`, `gama_core/security/fs_policy_defaults.py`, `gama_core/runtime/optional_modules.py` i `gama_core/security/sandbox_masks.py`, mali wiring tipovi/moduli u `gama_core/runtime/wiring_types.py`, `gama_core/web/handler_paths.py`, `gama_core/runtime/mcp_bridge_wiring.py`, `gama_core/runtime/prompt_wiring.py`, `gama_core/runtime/requests_keepalive.py`, `gama_core/runtime/public_profile_overrides.py` 116 helper funkcija u `gama_core/runtime/small_helpers.py`, 51 path konstanti u `gama_core/runtime/harness_paths.py` i 14 startup blokova u `gama_core/runtime/startup_wiring.py`, HarnessHandler helper metode u `gama_core/web/handler_methods.py`, blank linije izvan multiline stringova uklonjene, 1.955 wrapper bloka u 2-line formatu.
- **gama_core paketi sada sadrže:** HTTP GET/POST handlere (`web/get_impl.py`, `web/post_impl.py`), agent loop (`agent/run_agent_core.py`), tool dispatch (`llm/lg_dispatch.py`) i 1.955 wrapper blokova u 2-line formatu (import + one-line `def ...: return ...`).
- **Testovi:** trenutni puni pytest: 27.638 passed / 97 skipped.
- **Sigurnosni sken:** CLEAN.
- **Dokumentacija:** README, ARCHITECTURE i COMPARISON ažurirani na trenutni broj linija (5,1k) i broj testova. CHANGELOG brojevi po izdanjima ostaju historijski.
- **Status zaključaka:** originalni P0/P1 zaključci ostaju snapshot procjene i nisu retroaktivno prepisani, osim tamo gdje trenutna dokumentacija rješava zastarjelu formulaciju brojeva linija/testova ili opisa.
