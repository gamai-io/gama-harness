/* UI_I18N_V1: minimal EN/BS UI language layer (auto from navigator.language; override localStorage.gama_lang='en'|'bs'). */
(function () {
  "use strict";
  var saved = "";
  try { saved = String(localStorage.getItem("gama_lang") || "").toLowerCase(); } catch (e) {}
  var nav = "";
  try { nav = String((navigator.languages && navigator.languages[0]) || navigator.language || "bs").toLowerCase(); } catch (e2) {}
  /* UI_LANG_EN_DEFAULT_V1 (22.12.2026): user-facing UI is English by default;
     Bosnian is only used if explicitly selected with localStorage.gama_lang='bs'. */
  var lang = "en"; /* UI_LANG_EN_ONLY_V1 (22.12.2026): all user-facing UI in English */
  var D = {
    en: {
      send: "Send", stop: "■ Stop", placeholder: "Ask GAMA…", inputAria: "Message",
      newChat: "+ New chat", searchSessions: "Search sessions", skip: "Skip to message",
      hint: "Enter to send · Shift+Enter new line · / commands · @ files · Ctrl+K palette",
      queued: "Queued", queue: "Queue", queueTitle: "Queue message (does not interrupt current work)", queueAria: "Add to queue",
      stopTitle: "Stop (Esc)", stopAria: "Stop working",
      sendAria: "Send message", thinking: "Thinking", tools: "Tools", answering: "Answering",
      done: "Done", error: "Error", reasoning: "Reasoning", stop_label: "Stop",
      toolDenied: "Tool is not allowed in this session",
      attach: "Attach image or audio", more: "Composer options", model: "Model",
      newSessionTitle: "New session",
      inputTitle: "Enter to send · Shift+Enter new line",
      confidenceLabel: "Confidence",
      confSpeculative: "Speculative", confPlausible: "Plausible",
      confValidated: "Validated", confVerified: "Verified",
      previewFullWidth: "Full width",
      previewFullWidthTitle: "Toggle full-width preview",
      /* MCP_SETTINGS_PANEL_V1 */
      mcpSettings: "MCP & settings", mcpTabServers: "MCP servers", mcpTabStatus: "Settings / status",
      refresh: "Refresh", close: "Close", loading: "Loading…", loadErr: "Load failed",
      noToken: "No token — enter token (X-Token).", mcpNoServers: "No MCP servers.",
      mcpServer: "Server", mcpStatus: "Status", mcpTools: "Tools", mcpAlive: "alive", mcpDown: "down",
      mcpToolsBy: "Tools by backend", mcpTotalTools: "Total tools", mcpBackends: "Backends",
      mcpConfigured: "Configured", mcpEnabled: "Enabled", mcpDisabled: "Disabled",
      mcpNoTools: "no tools", mcpGatewayErr: "MCP gateway unavailable",
      stVersion: "Version", stModel: "Model", stProfile: "Profile", stTools: "Tools",
      stMcp: "MCP (alive/total)", stBudget: "Budget", stBusy: "Busy", stUptime: "Uptime",
      stEngines: "Engines", stDegraded: "Degraded", stStale: "Stale build", stService: "Service",
      stModelsRich: "Available models", stLocal: "Local UI settings (browser)",
      stToken: "Token", stTokenSet: "set", stTokenMissing: "missing",
      stLang: "Language", stTheme: "Theme", stMode: "Mode", stNotify: "Notifications",
      stServer: "Server status", stNoSettingsApi: "Server has no settings endpoint — read-only view of /health and /stats.",
      yes: "yes", no: "no", off: "off", on: "on", unlimited: "unlimited"
    },
    bs: {
      send: "Pošalji", stop: "■ Stop", placeholder: "Pitaj GAMA…", inputAria: "Poruka",
      newChat: "+ Nova sesija", searchSessions: "Pretraži sesije", skip: "Preskoči na poruku",
      hint: "Enter pošalji · Shift+Enter novi red · / komande · @ fajlovi · Ctrl+K paleta",
      queued: "Dodato u red", queue: "U red", queueTitle: "Stavi poruku u red (ne prekida rad)", queueAria: "Stavi u red",
      stopTitle: "Prekini rad (Esc)", stopAria: "Prekini rad",
      sendAria: "Pošalji poruku", thinking: "Razmišljam", tools: "Alati", answering: "Odgovaram",
      done: "Gotovo", error: "Greška", reasoning: "Razmišljanje", stop_label: "Stop",
      toolDenied: "Alat nije dozvoljen u ovoj sesiji",
      attach: "Priloži sliku ili zvuk", more: "Opcije kompozitora", model: "Model",
      newSessionTitle: "Nova sesija",
      inputTitle: "Enter pošalji · Shift+Enter novi red",
      confidenceLabel: "Pouzdanost",
      confSpeculative: "Spekulativno", confPlausible: "Vjerovatno",
      confValidated: "Validirano", confVerified: "Verificirano",
      previewFullWidth: "Puna širina",
      previewFullWidthTitle: "Uključi/isključi prikaz preko pune širine",
      /* MCP_SETTINGS_PANEL_V1 */
      mcpSettings: "MCP i postavke", mcpTabServers: "MCP serveri", mcpTabStatus: "Postavke / status",
      refresh: "Osvježi", close: "Zatvori", loading: "Učitavam…", loadErr: "Greška pri učitavanju",
      noToken: "Nema tokena — unesi token (X-Token).", mcpNoServers: "Nema MCP servera.",
      mcpServer: "Server", mcpStatus: "Status", mcpTools: "Alati", mcpAlive: "živ", mcpDown: "ne radi",
      mcpToolsBy: "Alati po backendu", mcpTotalTools: "Ukupno alata", mcpBackends: "Backendi",
      mcpConfigured: "Konfigurisani", mcpEnabled: "Uključeni", mcpDisabled: "Isključeni",
      mcpNoTools: "nema alata", mcpGatewayErr: "MCP gateway nedostupan",
      stVersion: "Verzija", stModel: "Model", stProfile: "Profil", stTools: "Alati",
      stMcp: "MCP (živi/ukupno)", stBudget: "Budžet", stBusy: "Zauzet", stUptime: "Uptime",
      stEngines: "Engine-i", stDegraded: "Degradirano", stStale: "Zastarjeli build", stService: "Servis",
      stModelsRich: "Dostupni modeli", stLocal: "Lokalne UI postavke (preglednik)",
      stToken: "Token", stTokenSet: "postavljen", stTokenMissing: "nedostaje",
      stLang: "Jezik", stTheme: "Tema", stMode: "Režim", stNotify: "Notifikacije",
      stServer: "Status servera", stNoSettingsApi: "Server nema settings endpoint — read-only prikaz /health i /stats.",
      yes: "da", no: "ne", off: "isklj.", on: "uklj.", unlimited: "bez limita"
    }
  };
  function t(key) {
    var l = D[lang] || D.bs;
    if (Object.prototype.hasOwnProperty.call(l, key)) return l[key];
    return (D.bs[key] !== undefined ? D.bs[key] : key);
  }
  function setText(id, val) { var n = document.getElementById(id); if (n) n.textContent = val; }
  function setAttr(id, attr, val) { var n = document.getElementById(id); if (n) n.setAttribute(attr, val); }
  function apply() {
    try {
      document.documentElement.lang = lang;
      setText("send", t("send"));
      setAttr("send", "aria-label", t("sendAria"));
      setAttr("input", "placeholder", t("placeholder"));
      setAttr("input", "aria-label", t("inputAria"));
      setAttr("input", "title", t("inputTitle"));
      setAttr("stop", "title", t("stopTitle"));
      setAttr("stop", "aria-label", t("stopAria"));
      setText("queueBtn", t("queue"));
      setAttr("queueBtn", "title", t("queueTitle"));
      setAttr("queueBtn", "aria-label", t("queueAria"));
      var ns = document.getElementById("newSession"); if (ns) ns.textContent = t("newChat");
      setAttr("newSession", "title", t("newSessionTitle") + " (Alt+N)");
      setAttr("sessionSearch", "placeholder", t("searchSessions"));
      setAttr("sessionSearch", "aria-label", t("searchSessions"));
      var skip = document.querySelector(".skip-link"); if (skip) skip.textContent = t("skip");
      var hint = document.getElementById("composerHint"); if (hint) hint.textContent = t("hint");
      var ab = document.getElementById("attachBtn"); if (ab) { ab.setAttribute("aria-label", t("attach")); ab.setAttribute("title", t("attach")); }
      var mb = document.getElementById("composerMoreBtn"); if (mb) { mb.setAttribute("aria-label", t("more")); mb.setAttribute("title", t("more")); }
      var mp = document.getElementById("modelPill"); if (mp && !mp.getAttribute("aria-label")) mp.setAttribute("aria-label", t("model"));
      /* JCODE_PREVIEW_FULLWIDTH_V1 */
      setText("fileViewerFullWidth", t("previewFullWidth"));
      setAttr("fileViewerFullWidth", "title", t("previewFullWidthTitle"));
      setAttr("fileViewerFullWidth", "aria-label", t("previewFullWidthTitle"));
      /* MCP_SETTINGS_PANEL_V1 */
      setText("mcpSettingsTitle", t("mcpSettings"));
      setText("mcpTabServers", t("mcpTabServers"));
      setText("mcpTabStatus", t("mcpTabStatus"));
      setText("mcpServersReload", t("refresh"));
      setText("mcpStatusReload", t("refresh"));
      setText("mMcpSettings", "⚙ " + t("mcpSettings"));
      setAttr("mcpSettingsBtn", "aria-label", t("mcpSettings"));
      setAttr("mcpSettingsBtn", "title", t("mcpSettings"));
      setAttr("mcpSettingsClose", "aria-label", t("close"));
      document.body.setAttribute("data-lang", lang);
    } catch (e) {}
  }
  window.GamaI18n = { lang: lang, t: t, apply: apply, set: function (l) { lang = (l === "en" ? "en" : "bs"); try { localStorage.setItem("gama_lang", lang); } catch (e) {} apply(); } };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
  else apply();
  window.addEventListener("load", apply);
})();
