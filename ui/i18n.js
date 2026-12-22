/* UI_I18N_V1: English UI strings (single language). */
(function () {
  "use strict";
  var lang = "en";
  var D = {
    en: {
      send: "Send", stop: "■ Stop", placeholder: "Ask GAMACODE…", inputAria: "Message",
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
      mcpSettings: "Settings", mcpTabProviders: "AI provider & API key", mcpTabServers: "MCP servers", mcpTabStatus: "Settings / status",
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
      stServer: "Server status", stNoSettingsApi: "Provider and API-key settings are available in the AI provider & API key tab.",
      yes: "yes", no: "no", off: "off", on: "on", unlimited: "unlimited"
    }
  };
  function t(key) {
    var l = D.en || {};
    return Object.prototype.hasOwnProperty.call(l, key) ? l[key] : key;
  }
  function setText(id, val) { var n = document.getElementById(id); if (n) n.textContent = val; }
  function setAttr(id, attr, val) { var n = document.getElementById(id); if (n) n.setAttribute(attr, val); }
  function apply() {
    try {
      document.documentElement.lang = "en";
      setText("send", t("send")); setAttr("send", "aria-label", t("sendAria"));
      setAttr("input", "placeholder", t("placeholder")); setAttr("input", "aria-label", t("inputAria")); setAttr("input", "title", t("inputTitle"));
      setAttr("stop", "title", t("stopTitle")); setAttr("stop", "aria-label", t("stopAria"));
      setText("queueBtn", t("queue")); setAttr("queueBtn", "title", t("queueTitle")); setAttr("queueBtn", "aria-label", t("queueAria"));
      setText("newSession", t("newChat")); setAttr("newSession", "title", t("newSessionTitle") + " (Alt+N)");
      setAttr("sessionSearch", "placeholder", t("searchSessions")); setAttr("sessionSearch", "aria-label", t("searchSessions"));
      var skip = document.querySelector(".skip-link"); if (skip) skip.textContent = t("skip");
      var hint = document.getElementById("composerHint"); if (hint) hint.textContent = t("hint");
      var ab = document.getElementById("attachBtn"); if (ab) { ab.setAttribute("aria-label", t("attach")); ab.setAttribute("title", t("attach")); }
      var mb = document.getElementById("composerMoreBtn"); if (mb) { mb.setAttribute("aria-label", t("more")); mb.setAttribute("title", t("more")); }
      var mp = document.getElementById("modelPill"); if (mp && !mp.getAttribute("aria-label")) mp.setAttribute("aria-label", t("model"));
      setText("fileViewerFullWidth", t("previewFullWidth")); setAttr("fileViewerFullWidth", "title", t("previewFullWidthTitle")); setAttr("fileViewerFullWidth", "aria-label", t("previewFullWidthTitle"));
      setText("mcpSettingsTitle", t("mcpSettings")); setText("mcpTabProviders", t("mcpTabProviders")); setText("mcpTabServers", t("mcpTabServers")); setText("mcpTabStatus", t("mcpTabStatus"));
      setText("mcpServersReload", t("refresh")); setText("mcpStatusReload", t("refresh")); setText("mMcpSettings", "⚙ " + t("mcpSettings"));
      setAttr("mcpSettingsBtn", "aria-label", t("mcpSettings")); setAttr("mcpSettingsBtn", "title", t("mcpSettings")); setAttr("mcpSettingsClose", "aria-label", t("close"));
      document.body.setAttribute("data-lang", "en");
    } catch (e) {}
  }
  window.GamaI18n = { lang: "en", t: t, apply: apply, set: function () { apply(); } };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", apply);
  else apply();
  window.addEventListener("load", apply);
})();
