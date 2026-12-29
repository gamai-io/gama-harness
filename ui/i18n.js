/* UI_I18N_V2: English + Bosnian UI strings, persisted language switch (BS/EN). */
(function () {
  "use strict";
  var D = {
    en: {
      send: "Send", stop: "■ Stop", placeholder: "Ask GAMACODE…", inputAria: "Message",
      newChat: "+ New session", searchSessions: "Search sessions", skip: "Skip to message",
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
      yes: "yes", no: "no", off: "off", on: "on", unlimited: "unlimited",
      steps: "Steps", langLabel: "Language", sidebarSessions: "Sessions", hideTest: "Tests",
      filterAll: "All", filterPinned: "Pinned", filterRecent: "Recent", settingsTitle: "Settings",
      serversTab: "MCP servers", statusTab: "Settings / status", sessionsLabel: "Session",
      skipToInput: "Skip to message",
      permLbl: "Permissions", permYolo: "Yolo — allow all", permAcceptEdits: "Accept edits", permAsk: "Ask before changes", permPlan: "Plan only", permDefault: "Rules only",
      updButton: "Update", updCheckAgain: "Check again", updRelease: "Release page",
      filesTab: "Files", changesTab: "Changes", filesTitle: "Files & changes", fileSearch: "Search file in folder…", fileUp: "↑ Up", fileRefresh: "Refresh",
      agentsTab: "Agents", newTab: "New session",
      resumeChip: "▶ Resume", resumeChipTitle: "Resume from saved state",
      provSave: "Save & use", provTest: "Test connection",
      closeSidebar: "Close sidebar", openSidebar: "Open sidebar", sidebarTitle: "Sidebar",
      installApp: "⬇ Install app", installAppTitle: "Install GAMACODE as an app on phone/desktop",
      terminal: "Terminal", terminalTitle: "Terminal (Ctrl+`)",
      splitView: "Split view", splitTitle: "Split: chat | panel (Ctrl+Shift+\\)",
      keyboardHelp: "Keyboard help", keysTitle: "Keys (?)",
      langTitle: "Language / Jezik",
      themeLight: "Light", themeDark: "Dark",
      themeTitle: "Theme: %s (click to toggle, T)", themeAria: "Theme: %s"
    },
    bs: {
      send: "Pošalji", stop: "■ Zaustavi", placeholder: "Pitaj GAMACODE…", inputAria: "Poruka",
      newChat: "+ Nova sesija", searchSessions: "Pretraži sesije", skip: "Preskoči na poruku",
      hint: "Enter šalje · Shift+Enter novi red · / komande · @ fajlovi · Ctrl+K paleta",
      queued: "U redu", queue: "Red", queueTitle: "Stavi poruku u red (ne prekida trenutni rad)", queueAria: "Dodaj u red",
      stopTitle: "Zaustavi (Esc)", stopAria: "Zaustavi rad",
      sendAria: "Pošalji poruku", thinking: "Razmišljam", tools: "Alati", answering: "Odgovaram",
      done: "Gotovo", error: "Greška", reasoning: "Razmišljanje", stop_label: "Zaustavi",
      toolDenied: "Alat nije dozvoljen u ovoj sesiji",
      attach: "Priloži sliku ili zvuk", more: "Opcije poruke", model: "Model",
      newSessionTitle: "Nova sesija",
      inputTitle: "Enter šalje · Shift+Enter novi red",
      confidenceLabel: "Pouzdanost",
      confSpeculative: "Spekulativno", confPlausible: "Vjerovatno",
      confValidated: "Validirano", confVerified: "Provjereno",
      previewFullWidth: "Puna širina",
      previewFullWidthTitle: "Uključi/isključi prikaz pune širine",
      mcpSettings: "Podešavanja", mcpTabProviders: "AI provajder i API ključ", mcpTabServers: "MCP serveri", mcpTabStatus: "Podešavanja / status",
      refresh: "Osvježi", close: "Zatvori", loading: "Učitavam…", loadErr: "Učitavanje nije uspjelo",
      noToken: "Nema tokena — unesi token (X-Token).", mcpNoServers: "Nema MCP servera.",
      mcpServer: "Server", mcpStatus: "Status", mcpTools: "Alati", mcpAlive: "radi", mcpDown: "ne radi",
      mcpToolsBy: "Alati po backendu", mcpTotalTools: "Ukupno alata", mcpBackends: "Backendi",
      mcpConfigured: "Podešeno", mcpEnabled: "Uključeno", mcpDisabled: "Isključeno",
      mcpNoTools: "nema alata", mcpGatewayErr: "MCP gateway nedostupan",
      stVersion: "Verzija", stModel: "Model", stProfile: "Profil", stTools: "Alati",
      stMcp: "MCP (radi/ukupno)", stBudget: "Budžet", stBusy: "Zauzeće", stUptime: "Radi od",
      stEngines: "Motori", stDegraded: "Degradirano", stStale: "Stari build", stService: "Servis",
      stModelsRich: "Dostupni modeli", stLocal: "Lokalna podešavanja (browser)",
      stToken: "Token", stTokenSet: "postavljen", stTokenMissing: "nedostaje",
      stLang: "Jezik", stTheme: "Tema", stMode: "Režim", stNotify: "Notifikacije",
      stServer: "Status servera", stNoSettingsApi: "Podešavanja provajdera i API ključa su u tabu AI provajder i API ključ.",
      yes: "da", no: "ne", off: "isključeno", on: "uključeno", unlimited: "neograničeno",
      steps: "Koraci", langLabel: "Jezik", sidebarSessions: "Sesije", hideTest: "Testovi",
      filterAll: "Sve", filterPinned: "Zakačene", filterRecent: "Nedavne", settingsTitle: "Podešavanja",
      serversTab: "MCP serveri", statusTab: "Podešavanja / status", sessionsLabel: "Sesija",
      skipToInput: "Preskoči na poruku",
      permLbl: "Dozvole", permYolo: "Yolo (sve dozvoljeno)", permAcceptEdits: "Prihvati izmjene", permAsk: "Pitaj prije izmjena", permPlan: "Samo plan (read-only)", permDefault: "Samo pravila",
      updButton: "Ažuriraj", updCheckAgain: "Provjeri ponovo", updRelease: "Stranica izdanja",
      filesTab: "Datoteke", changesTab: "Promjene", filesTitle: "Datoteke i promjene", fileSearch: "Traži fajl u folderu…", fileUp: "↑ Gore", fileRefresh: "Osvježi",
      agentsTab: "Agenti", newTab: "Nova sesija",
      resumeChip: "▶ Nastavi", resumeChipTitle: "Nastavi iz sačuvanog stanja",
      provSave: "Sačuvaj i koristi", provTest: "Testiraj vezu",
      closeSidebar: "Zatvori bočnu traku", openSidebar: "Otvori bočnu traku", sidebarTitle: "Bočna traka",
      installApp: "⬇ Instaliraj aplikaciju", installAppTitle: "Instaliraj GAMACODE kao aplikaciju na telefonu/računaru",
      terminal: "Terminal", terminalTitle: "Terminal (Ctrl+`)",
      splitView: "Podijeljeni prikaz", splitTitle: "Podijeljeno: chat | panel (Ctrl+Shift+\\)",
      keyboardHelp: "Pomoć za tastaturu", keysTitle: "Tipke (?)",
      langTitle: "Jezik / Language",
      themeLight: "Svijetlo", themeDark: "Tamno",
      themeTitle: "Tema: %s (klik za promjenu, T)", themeAria: "Tema: %s"
    }
  };
  var lang = "en";
  function t(key) {
    var l = D[lang] || D.en;
    if (Object.prototype.hasOwnProperty.call(l, key)) return l[key];
    return Object.prototype.hasOwnProperty.call(D.en, key) ? D.en[key] : key;
  }
  function setText(id, val) { var n = document.getElementById(id); if (n) n.textContent = val; }
  function setAttr(id, attr, val) { var n = document.getElementById(id); if (n) n.setAttribute(attr, val); }
  function detect() {
    try { var s = localStorage.getItem("gama_ui_lang"); if (s === "bs" || s === "en") return s; } catch (e) {}
    try {
      var n = String((navigator.languages && navigator.languages[0]) || navigator.language || "en").toLowerCase();
      if (/^(bs|hr|sr|sh|sl|cnr)/.test(n)) return "bs";
    } catch (e2) {}
    return "en";
  }
  function applyStatic() {
    var bs = lang === "bs";
    try {
      var lab = document.querySelector(".side-sec .side-label"); if (lab) lab.textContent = t("sidebarSessions");
      var hb = document.querySelector("#hideBench + span"); if (hb) hb.textContent = t("hideTest");
      var fa = document.querySelector('#sessionFilter [data-filter="all"]'); if (fa) fa.textContent = t("filterAll");
      var fp = document.querySelector('#sessionFilter [data-filter="pinned"]'); if (fp) fp.textContent = t("filterPinned");
      var fr = document.querySelector('#sessionFilter [data-filter="recent"]'); if (fr) fr.textContent = t("filterRecent");
      var sk = document.querySelector(".skip-link"); if (sk) sk.textContent = t("skipToInput");
      var sel = document.getElementById("uiLang"); if (sel && sel.value !== lang) sel.value = lang;
    } catch (e) {}
    document.documentElement.lang = bs ? "bs" : "en";
    document.body.setAttribute("data-lang", lang);
  }
  function apply() {
    try {
      Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (n) {
        var k = n.getAttribute("data-i18n"); if (k) n.textContent = t(k);
      });
      Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-title]"), function (n) {
        var k = n.getAttribute("data-i18n-title"); if (k) n.setAttribute("title", t(k));
      });
      Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-aria]"), function (n) {
        var k = n.getAttribute("data-i18n-aria"); if (k) n.setAttribute("aria-label", t(k));
      });
      setText("send", t("send")); setAttr("send", "aria-label", t("sendAria"));
      setAttr("input", "placeholder", t("placeholder")); setAttr("input", "aria-label", t("inputAria")); setAttr("input", "title", t("inputTitle"));
      setText("stop", t("stop")); setAttr("stop", "title", t("stopTitle")); setAttr("stop", "aria-label", t("stopAria"));
      setText("queueBtn", t("queue")); setAttr("queueBtn", "title", t("queueTitle")); setAttr("queueBtn", "aria-label", t("queueAria"));
      setText("newSession", t("newChat")); setAttr("newSession", "title", t("newSessionTitle") + " (Alt+N)");
      setAttr("sessionSearch", "placeholder", t("searchSessions")); setAttr("sessionSearch", "aria-label", t("searchSessions"));
      var hint = document.getElementById("composerHint"); if (hint) hint.textContent = t("hint");
      var ab = document.getElementById("attachBtn"); if (ab) { ab.setAttribute("aria-label", t("attach")); ab.setAttribute("title", t("attach")); }
      var mb = document.getElementById("composerMoreBtn"); if (mb) { mb.setAttribute("aria-label", t("more")); mb.setAttribute("title", t("more")); }
      var mp = document.getElementById("modelPill"); if (mp && !mp.getAttribute("aria-label")) mp.setAttribute("aria-label", t("model"));
      setText("fileViewerFullWidth", t("previewFullWidth")); setAttr("fileViewerFullWidth", "title", t("previewFullWidthTitle")); setAttr("fileViewerFullWidth", "aria-label", t("previewFullWidthTitle"));
      setText("mcpSettingsTitle", t("settingsTitle")); setText("mcpTabProviders", t("mcpTabProviders")); setText("mcpTabServers", t("mcpTabServers")); setText("mcpTabStatus", t("mcpTabStatus"));
      setText("mcpServersReload", t("refresh")); setText("mcpStatusReload", t("refresh")); setText("mMcpSettings", "⚙ " + t("mcpSettings"));
      setAttr("mcpSettingsBtn", "aria-label", t("mcpSettings")); setAttr("mcpSettingsBtn", "title", t("mcpSettings")); setAttr("mcpSettingsClose", "aria-label", t("close"));
      var resume = document.getElementById("resumeChip"); if (resume) { resume.textContent = t("resumeChip"); resume.title = t("resumeChipTitle"); }
      var provSave = document.getElementById("provSave"); if (provSave) provSave.textContent = t("provSave");
      var provTest = document.getElementById("provTest"); if (provTest) provTest.textContent = t("provTest");
      var pl = document.querySelector(".perm-lbl"); if (pl) pl.textContent = t("permLbl");
      var _po = { yolo: t("permYolo"), acceptEdits: t("permAcceptEdits"), ask: t("permAsk"), plan: t("permPlan"), "default": t("permDefault") };
      ["permModeSelect", "permModeMenu"].forEach(function (id) {
        var s = document.getElementById(id); if (!s) return;
        Array.prototype.forEach.call(s.options, function (o) { if (_po[o.value]) o.textContent = _po[o.value]; });
      });
      var ul = document.getElementById("updateLabel"); if (ul) ul.textContent = t("updButton");
      var uc = document.getElementById("updateCheckBtn"); if (uc) uc.textContent = t("updCheckAgain");
      var ur = document.getElementById("updateRelease"); if (ur) ur.textContent = t("updRelease");
      var dfb = document.getElementById("devFilesBtn"); if (dfb) dfb.textContent = t("filesTab");
      var agb = document.getElementById("agentsBtn"); if (agb) agb.textContent = t("agentsTab");
      var dpt = document.getElementById("devPanelTitle"); if (dpt) dpt.textContent = t("filesTitle");
      var dtf = document.getElementById("devTabFiles"); if (dtf) dtf.textContent = t("filesTab");
      var dtc = document.getElementById("devTabChanges"); if (dtc) dtc.textContent = t("changesTab");
      var fts = document.getElementById("fileTreeSearch"); if (fts) fts.placeholder = t("fileSearch");
      var ftu = document.getElementById("fileTreeUp"); if (ftu) ftu.textContent = t("fileUp");
      var ftr = document.getElementById("fileTreeReload"); if (ftr) ftr.textContent = t("fileRefresh");
      applyStatic();
    } catch (e) {}
  }
  function wire() {
    var sel = document.getElementById("uiLang");
    if (sel && !sel.__gamaWired) {
      sel.__gamaWired = true;
      sel.addEventListener("change", function () { set(sel.value); });
    }
  }
  function set(l) {
    lang = (String(l || "en").toLowerCase() === "bs") ? "bs" : "en";
    try { localStorage.setItem("gama_ui_lang", lang); } catch (e) {}
    apply(); wire();
    try { document.dispatchEvent(new CustomEvent("gama:lang", { detail: lang })); } catch (eL) {}
  }
  window.GamaI18n = {
    get lang() { return lang; },
    t: t, apply: apply, set: set,
    setLang: set,
    strings: function () { return D[lang] || D.en; }
  };
  function init() { lang = detect(); apply(); wire(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
  window.addEventListener("load", function () { apply(); wire(); });
})();
