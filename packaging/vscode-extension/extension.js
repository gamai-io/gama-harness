'use strict';

// GAMA Code VS Code extension v0.
// Plain JS, zero npm dependencies, no build step.
// Talks to the local GAMA harness using Node's http/https modules directly.

const vscode = require('vscode');
const http = require('http');
const https = require('https');
const crypto = require('crypto');

const TOKEN_SECRET_KEY = 'gamacode.token';
const SID_STATE_KEY = 'gamacode.sid';
const MAX_REDIRECTS = 3;

let outputChannel = null;
let activeChat = null; // { sid, req, stopped }
let statusBarItem = null;

const EXPLAIN_PROMPT =
  'Explain the selected code: what it does, key control flow, inputs/outputs and any non-obvious behavior. Do not modify files.';
const FIND_BUGS_PROMPT =
  'Review the selection for bugs: logic errors, edge cases, error handling, security issues and race conditions. List concrete findings with line references. Do not modify files.';

function getOutput() {
  if (!outputChannel) {
    outputChannel = vscode.window.createOutputChannel('GAMA Code');
  }
  return outputChannel;
}

function getConfig() {
  return vscode.workspace.getConfiguration('gamacode');
}

function getHarnessUrl() {
  const raw = String(getConfig().get('harnessUrl') || 'http://127.0.0.1:7125').trim();
  let parsed;
  try {
    parsed = new URL(raw);
  } catch (e) {
    throw new Error('Invalid gamacode.harnessUrl: ' + raw);
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Unsupported harness URL scheme: ' + parsed.protocol);
  }
  return parsed;
}

function getTimeoutMs() {
  const sec = Number(getConfig().get('timeoutSec'));
  const safe = Number.isFinite(sec) && sec > 0 ? sec : 600;
  return Math.round(safe * 1000);
}

function getVerifyTls() {
  const val = getConfig().get('verifyTls');
  return val === undefined ? true : Boolean(val);
}

function isLoopbackHost(hostname) {
  const h = String(hostname || '').toLowerCase();
  return h === 'localhost' || h === '127.0.0.1' || h === '::1' || h === '[::1]';
}

// Refuse to send a token over plain http:// to any non-loopback host.
function assertSafeTokenTransport(baseUrl, token) {
  if (token && baseUrl.protocol === 'http:' && !isLoopbackHost(baseUrl.hostname)) {
    throw new Error(
      'Refusing to send token over plain http:// to non-loopback host "' +
        baseUrl.hostname +
        '". Use https:// or a loopback address (127.0.0.1 / localhost / ::1).'
    );
  }
}

function effectivePort(u) {
  if (u.port) {
    return String(u.port);
  }
  return u.protocol === 'https:' ? '443' : '80';
}

function isSameOrigin(a, b) {
  return (
    a.protocol === b.protocol &&
    String(a.hostname).toLowerCase() === String(b.hostname).toLowerCase() &&
    effectivePort(a) === effectivePort(b)
  );
}

function resolveSid(context) {
  const configured = String(getConfig().get('sessionId') || '').trim();
  if (configured) {
    return configured;
  }
  let sid = context.workspaceState.get(SID_STATE_KEY);
  if (!sid) {
    sid = 'vscode-' + crypto.randomBytes(8).toString('hex');
    context.workspaceState.update(SID_STATE_KEY, sid);
  }
  return sid;
}

async function getToken(context) {
  const tok = await context.secrets.get(TOKEN_SECRET_KEY);
  return tok || '';
}

function buildUrl(base, pathAndQuery) {
  return new URL(pathAndQuery, base.origin);
}

function requestHeaders(base, token, hasBody) {
  assertSafeTokenTransport(base, token);
  const headers = {
    'Accept': 'application/json, text/event-stream'
  };
  if (token) {
    headers['X-Token'] = token;
  }
  if (hasBody) {
    headers['Content-Type'] = 'application/json';
  }
  return headers;
}

// Perform one HTTP(S) request. Calls onResponse(res) for the final response.
// Follows same-origin redirects only; cross-origin redirects are rejected.
function openRequest(opts, redirectsLeft, onResponse, onError) {
  const method = opts.method || 'GET';
  const bodyBuf = opts.body === undefined ? null : Buffer.from(JSON.stringify(opts.body), 'utf8');
  const target = opts.url;
  const headers = requestHeaders(target, opts.token, bodyBuf !== null);
  if (bodyBuf !== null) {
    headers['Content-Length'] = String(bodyBuf.length);
  }
  const mod = target.protocol === 'https:' ? https : http;
  const reqOpts = {
    protocol: target.protocol,
    hostname: target.hostname,
    port: target.port || (target.protocol === 'https:' ? 443 : 80),
    path: target.pathname + target.search,
    method: method,
    headers: headers
  };
  if (target.protocol === 'https:') {
    reqOpts.rejectUnauthorized = opts.verifyTls !== false;
  }

  let settled = false;
  const finishErr = (err) => {
    if (!settled) {
      settled = true;
      onError(err);
    }
  };

  let req;
  try {
    req = mod.request(reqOpts, (res) => {
      const status = res.statusCode || 0;
      const loc = res.headers.location;
      if (status >= 300 && status < 400 && loc) {
        res.resume();
        if (redirectsLeft <= 0) {
          finishErr(new Error('Too many redirects from harness'));
          return;
        }
        let nextUrl;
        try {
          nextUrl = new URL(loc, target);
        } catch (e) {
          finishErr(new Error('Invalid redirect location from harness'));
          return;
        }
        if (nextUrl.protocol !== 'http:' && nextUrl.protocol !== 'https:') {
          finishErr(new Error('Rejected redirect to unsupported scheme: ' + nextUrl.protocol));
          return;
        }
        if (!isSameOrigin(target, nextUrl)) {
          finishErr(
            new Error(
              'Rejected cross-origin redirect from ' +
                target.origin +
                ' to ' +
                nextUrl.origin +
                ' (scheme/host/port must match)'
            )
          );
          return;
        }
        try {
          assertSafeTokenTransport(nextUrl, opts.token);
        } catch (e) {
          finishErr(e);
          return;
        }
        settled = true; // detach this request; the redirected request owns callbacks
        const nextOpts = Object.assign({}, opts, { url: nextUrl });
        if (opts.onRequest) {
          opts.onRequest(null);
        }
        openRequest(nextOpts, redirectsLeft - 1, onResponse, onError);
        return;
      }
      if (!settled) {
        settled = true;
        onResponse(res);
      }
    });
  } catch (e) {
    finishErr(e);
    return null;
  }

  if (opts.onRequest) {
    opts.onRequest(req);
  }

  const timer = setTimeout(() => {
    req.destroy(new Error('Request timed out after ' + Math.round(getTimeoutMs() / 1000) + 's'));
  }, getTimeoutMs());
  const clear = () => clearTimeout(timer);
  req.on('close', clear);
  req.on('error', (err) => {
    clear();
    finishErr(err);
  });
  if (bodyBuf !== null) {
    req.write(bodyBuf);
  }
  req.end();
  return req;
}

// Buffer a small JSON endpoint response, with same-origin redirect handling.
function requestJson(context, method, pathAndQuery, body) {
  return new Promise((resolve, reject) => {
    const base = getHarnessUrl();
    const url = buildUrl(base, pathAndQuery);
    return getToken(context).then((token) => {
      try {
        assertSafeTokenTransport(base, token);
      } catch (e) {
        reject(e);
        return;
      }
      const opts = {
        method: method,
        url: url,
        body: body,
        token: token,
        verifyTls: getVerifyTls()
      };
      openRequest(
        opts,
        MAX_REDIRECTS,
        (res) => {
          const chunks = [];
          res.on('data', (c) => chunks.push(c));
          res.on('end', () => {
            const text = Buffer.concat(chunks).toString('utf8');
            let json = null;
            try {
              json = JSON.parse(text);
            } catch (e) {
              json = null;
            }
            resolve({ status: res.statusCode || 0, text: text, json: json });
          });
          res.on('error', reject);
        },
        reject
      );
    });
  });
}

function formatJson(obj) {
  try {
    return JSON.stringify(obj, null, 2);
  } catch (e) {
    return String(obj);
  }
}

// Incremental SSE parser: feed chunks, get parsed {event, data} objects.
function createSseParser(onEvent) {
  let buf = '';
  let eventName = '';
  let dataLines = [];

  function dispatch() {
    if (dataLines.length === 0 && !eventName) {
      return;
    }
    const rawData = dataLines.join('\n');
    let parsed = rawData;
    if (rawData) {
      try {
        parsed = JSON.parse(rawData);
      } catch (e) {
        parsed = rawData;
      }
    } else {
      parsed = {};
    }
    const ev = eventName || 'message';
    eventName = '';
    dataLines = [];
    onEvent(ev, parsed);
  }

  function processLine(line) {
    if (line === '') {
      dispatch();
      return;
    }
    if (line.startsWith(':')) {
      return; // comment / keep-alive
    }
    const idx = line.indexOf(':');
    const field = idx === -1 ? line : line.slice(0, idx);
    let value = idx === -1 ? '' : line.slice(idx + 1);
    if (value.startsWith(' ')) {
      value = value.slice(1);
    }
    if (field === 'event') {
      eventName = value;
    } else if (field === 'data') {
      dataLines.push(value);
    }
  }

  return {
    push(chunk) {
      buf += chunk;
      let nl;
      while ((nl = buf.indexOf('\n')) !== -1) {
        let line = buf.slice(0, nl);
        buf = buf.slice(nl + 1);
        if (line.endsWith('\r')) {
          line = line.slice(0, -1);
        }
        processLine(line);
      }
    },
    end() {
      if (buf.length > 0) {
        let line = buf;
        if (line.endsWith('\r')) {
          line = line.slice(0, -1);
        }
        processLine(line);
        buf = '';
      }
      dispatch();
    }
  };
}

const MAX_CONTEXT_CHARS = 20000;
const PERMISSION_MODES = ['plan', 'ask', 'acceptEdits', 'yolo', 'default'];

// Read-only: collect the active selection (or whole file) as bounded prompt context.
function collectEditorContext() {
  const editor = vscode.window.activeTextEditor;
  if (!editor || !editor.document) {
    return null;
  }
  const doc = editor.document;
  const sel = editor.selection;
  const hasSelection = sel && !sel.isEmpty;
  let text = hasSelection ? doc.getText(sel) : doc.getText();
  let truncated = false;
  if (text.length > MAX_CONTEXT_CHARS) {
    text = text.slice(0, MAX_CONTEXT_CHARS);
    truncated = true;
  }
  const rel = vscode.workspace.asRelativePath(doc.uri, false);
  return {
    path: rel || doc.fileName || 'untitled',
    language: doc.languageId || 'plaintext',
    scope: hasSelection ? 'selection' : 'file',
    startLine: hasSelection ? sel.start.line + 1 : 1,
    endLine: hasSelection ? sel.end.line + 1 : doc.lineCount,
    truncated: truncated,
    text: text
  };
}

function buildSelectionPrompt(question, ctx) {
  if (!ctx) {
    return question;
  }
  const fence = '```';
  return (
    question +
    '\n\nContext (' + ctx.scope + ', read-only) from ' + ctx.path +
    ' [' + ctx.language + '] lines ' + ctx.startLine + '-' + ctx.endLine +
    (ctx.truncated ? ' (truncated to ' + MAX_CONTEXT_CHARS + ' chars)' : '') +
    ':\n' + fence + ctx.language + '\n' + ctx.text + '\n' + fence
  );
}

async function cmdChat(context) {
  const text = await vscode.window.showInputBox({
    prompt: 'Message to GAMA harness',
    placeHolder: 'Ask GAMA...'
  });
  if (text === undefined || !text.trim()) {
    return;
  }
  await sendChat(context, text.trim());
}

async function cmdAskSelection(context) {
  const ctx = collectEditorContext();
  if (!ctx) {
    vscode.window.showWarningMessage('GAMA: no active editor; open a file first');
    return;
  }
  const question = await vscode.window.showInputBox({
    prompt: 'Question about ' + ctx.scope + ' of ' + ctx.path,
    placeHolder: 'Explain this / find bugs / ...'
  });
  if (question === undefined || !question.trim()) {
    return;
  }
  await sendChat(context, buildSelectionPrompt(question.trim(), ctx), question.trim());
}

async function cmdNewSession(context) {
  const configured = String(getConfig().get('sessionId') || '').trim();
  const sid = 'vscode-' + crypto.randomBytes(8).toString('hex');
  await context.workspaceState.update(SID_STATE_KEY, sid);
  if (activeChat && activeChat.req) {
    activeChat.stopped = true;
    try {
      activeChat.req.destroy();
    } catch (e) {
      // ignore
    }
  }
  if (configured) {
    vscode.window.showWarningMessage(
      'GAMA: new session generated (' + sid + ') but gamacode.sessionId is set and still takes precedence'
    );
  } else {
    vscode.window.showInformationMessage('GAMA: new session ' + sid);
  }
}

async function cmdPermissionMode(context) {
  const picked = await vscode.window.showQuickPick(PERMISSION_MODES, {
    placeHolder: 'Select GAMA permission mode for this session'
  });
  if (!picked) {
    return;
  }
  let sid;
  try {
    const base = getHarnessUrl();
    const token = await getToken(context);
    assertSafeTokenTransport(base, token);
    sid = resolveSid(context);
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: ' + e.message);
    return;
  }
  try {
    const res = await requestJson(context, 'POST', '/permissions/mode', { sid: sid, mode: picked });
    getOutput().appendLine('[permissions/mode ' + res.status + '] ' + (res.json ? formatJson(res.json) : res.text));
    if (res.status === 200 && !(res.json && res.json.ok === false)) {
      vscode.window.showInformationMessage('GAMA: permission mode set to ' + picked);
    } else {
      vscode.window.showWarningMessage('GAMA: permission mode HTTP ' + res.status);
    }
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: permission mode failed: ' + e.message);
  }
}

async function cmdOpenUi() {
  try {
    const base = getHarnessUrl();
    // Never embed credentials or tokens in the URL.
    const target = new URL('/ui', base.origin);
    await vscode.env.openExternal(vscode.Uri.parse(target.toString()));
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: ' + e.message);
  }
}

async function sendChat(context, message, displayMessage) {
  const out = getOutput();

  let base;
  let token;
  let sid;
  try {
    base = getHarnessUrl();
    token = await getToken(context);
    assertSafeTokenTransport(base, token);
    sid = resolveSid(context);
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: ' + e.message);
    return;
  }

  if (activeChat && activeChat.req) {
    try {
      activeChat.req.destroy();
    } catch (e) {
      // ignore
    }
  }

  out.show(true);
  out.appendLine('');
  out.appendLine('> ' + (displayMessage || message));

  const url = buildUrl(base, '/chat_stream');
  const opts = {
    method: 'POST',
    url: url,
    body: { text: message, sid: sid },
    token: token,
    verifyTls: getVerifyTls(),
    onRequest: (req) => {
      if (req) {
        activeChat = { sid: sid, req: req, stopped: false };
      }
    }
  };

  await new Promise((resolve) => {
    let sawDelta = false;
    let sawError = false;
    let sawDone = false;
    let lineOpen = false;

    const endPartialLine = () => {
      if (lineOpen) {
        out.appendLine('');
        lineOpen = false;
      }
    };

    const appendSummary = (line) => {
      endPartialLine();
      out.appendLine(line);
    };

    const cleanSummary = (value, maxLen) => {
      let text = typeof value === 'string' ? value : '';
      text = text.replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim();
      return text.slice(0, maxLen);
    };

    const finish = () => {
      if (sawDelta) {
        out.appendLine('');
      }
      if (activeChat && activeChat.sid === sid) {
        activeChat = null;
      }
      resolve();
    };

    const parser = createSseParser((ev, data) => {
      const obj = data && typeof data === 'object' ? data : {};
      if (ev === 'delta') {
        const chunk = typeof obj.text === 'string' ? obj.text : '';
        if (chunk) {
          sawDelta = true;
          out.append(chunk);
          lineOpen = !chunk.endsWith('\n');
        }
      } else if (ev === 'status') {
        // Status events (elapsed/waiting) are parsed but kept out of the answer text.
      } else if (ev === 'diff') {
        const hasPath = typeof obj.path === 'string' && obj.path.length > 0;
        const hasAdded = typeof obj.added === 'number' && Number.isFinite(obj.added);
        const hasRemoved = typeof obj.removed === 'number' && Number.isFinite(obj.removed);
        const hasDiff = typeof obj.diff === 'string' && obj.diff.length > 0;
        if (hasPath || hasAdded || hasRemoved || hasDiff) {
          let added = hasAdded ? obj.added : null;
          let removed = hasRemoved ? obj.removed : null;
          if ((added === null || removed === null) && hasDiff) {
            const sample = obj.diff.slice(0, 100000);
            const lines = sample.split('\n');
            if (added === null) {
              added = lines.filter((l) => l.startsWith('+') && !l.startsWith('+++')).length;
            }
            if (removed === null) {
              removed = lines.filter((l) => l.startsWith('-') && !l.startsWith('---')).length;
            }
          }
          const cleanPath = hasPath ? cleanSummary(obj.path, 200) : '';
          const label = cleanPath || '(patch)';
          appendSummary('[diff] ' + label + ' +' + (added || 0) + ' -' + (removed || 0));
        }
      } else if (ev === 'edit_pending') {
        const cleanPath = typeof obj.path === 'string' ? cleanSummary(obj.path, 200) : '';
        const label = cleanPath || '(unknown)';
        appendSummary(
          '[pending edit] ' + label + ' \u2014 approval/candidate handled outside this read-only client; use the web UI to review/approve'
        );
      } else if (ev === 'tool_use') {
        const name = typeof obj.name === 'string' ? cleanSummary(obj.name, 80) : '';
        if (name) {
          appendSummary('[tool] ' + name);
        }
      } else if (ev === 'tool_result') {
        const name = (typeof obj.name === 'string' ? cleanSummary(obj.name, 80) : '') || '(tool)';
        const status = obj.ok === false ? 'failed' : 'ok';
        let line = '[tool result] ' + name + ' ' + status;
        if (typeof obj.ms === 'number' && Number.isFinite(obj.ms)) {
          line += ' ' + Math.round(obj.ms) + 'ms';
        }
        appendSummary(line);
      } else if (ev === 'error') {
        sawError = true;
        appendSummary('[error] ' + (obj.err || obj.error || JSON.stringify(obj)));
      } else if (ev === 'done') {
        sawDone = true;
        if (obj && obj.ok === false && !sawError) {
          appendSummary('[error] ' + (obj.err || 'stream failed'));
        }
        appendSummary('[done]');
      }
      // meta / init / other structured events are ignored in v0.
    });

    const fail = (err) => {
      const stopped = activeChat && activeChat.stopped;
      out.appendLine('');
      if (stopped) {
        out.appendLine('[stopped]');
      } else {
        out.appendLine('[error] ' + (err && err.message ? err.message : String(err)));
      }
      finish();
    };

    openRequest(
      opts,
      MAX_REDIRECTS,
      (res) => {
        const status = res.statusCode || 0;
        if (status !== 200) {
          const chunks = [];
          res.on('data', (c) => chunks.push(c));
          res.on('end', () => {
            const bodyText = Buffer.concat(chunks).toString('utf8');
            let detail = bodyText;
            try {
              const j = JSON.parse(bodyText);
              detail = j.err || j.error || bodyText;
            } catch (e) {
              // keep raw text
            }
            out.appendLine('');
            out.appendLine('[error] HTTP ' + status + ': ' + String(detail).slice(0, 500));
            finish();
          });
          res.on('error', fail);
          return;
        }
        res.setEncoding('utf8');
        res.on('data', (chunk) => {
          try {
            parser.push(chunk);
          } catch (e) {
            fail(e);
          }
        });
        res.on('end', () => {
          try {
            parser.end();
          } catch (e) {
            fail(e);
          }
          if (!sawDone) {
            out.appendLine('');
            out.appendLine(sawError ? '[stream ended]' : '[stream ended without done event]');
          }
          finish();
        });
        res.on('error', fail);
      },
      fail
    );
  });
}

async function cmdStop(context) {
  let base;
  let token;
  let sid;
  try {
    base = getHarnessUrl();
    token = await getToken(context);
    assertSafeTokenTransport(base, token);
    sid = resolveSid(context);
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: ' + e.message);
    return;
  }

  if (activeChat && activeChat.req) {
    activeChat.stopped = true;
    try {
      activeChat.req.destroy();
    } catch (e) {
      // ignore
    }
  }

  try {
    const res = await requestJson(context, 'POST', '/stop', { sid: sid });
    const detail = res.json ? formatJson(res.json) : res.text;
    getOutput().appendLine('[stop ' + res.status + '] ' + detail);
    if (res.status === 200 && res.json && res.json.ok) {
      vscode.window.showInformationMessage('GAMA: stop requested for ' + sid);
    } else {
      vscode.window.showWarningMessage('GAMA: stop HTTP ' + res.status);
    }
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: stop failed: ' + e.message);
  }
}

async function cmdStatus(context) {
  let token;
  let sid;
  try {
    const base = getHarnessUrl();
    token = await getToken(context);
    assertSafeTokenTransport(base, token);
    sid = resolveSid(context);
  } catch (e) {
    vscode.window.showErrorMessage('GAMA: ' + e.message);
    return;
  }
  const out = getOutput();

  try {
    const health = await requestJson(context, 'GET', '/health', undefined);
    out.appendLine('[health ' + health.status + '] ' + (health.json ? formatJson(health.json) : health.text));

    const session = await requestJson(context, 'GET', '/session?sid=' + encodeURIComponent(sid), undefined);
    out.appendLine('[session ' + session.status + '] ' + (session.json ? formatJson(session.json) : session.text));

    const ver = describeVersion(health.json);
    setStatusBar(health.status === 200 && !(health.json && health.json.ok === false) ? 'ok' : 'error', ver.text || 'status');
    let summary = 'GAMA: health HTTP ' + health.status + ', session HTTP ' + session.status + ' (sid ' + sid + ')';
    if (health.json && health.json.ok === false) {
      summary += ' - health reports not ok';
    }
    vscode.window.showInformationMessage(summary);
  } catch (e) {
    out.appendLine('[status error] ' + e.message);
    setStatusBar('error', 'offline');
    vscode.window.showErrorMessage('GAMA: status failed: ' + e.message);
  }
}

function pickField(obj, names) {
  if (!obj || typeof obj !== 'object') {
    return '';
  }
  for (const n of names) {
    const v = obj[n];
    if (typeof v === 'string' || typeof v === 'number') {
      const t = String(v).trim();
      if (t) {
        return t.slice(0, 40);
      }
    }
  }
  return '';
}

function describeVersion(health) {
  const version = pickField(health, ['ver', 'version', 'gama_version']);
  const build = pickField(health, ['build', 'build_id', 'commit', 'git_sha', 'sha']);
  const parts = [];
  if (version) {
    parts.push('v' + version);
  }
  if (build) {
    parts.push('build ' + build);
  }
  return { version: version, build: build, text: parts.join(' ') };
}

// Status bar is refreshed only on activate/status/test (no polling).
function setStatusBar(state, detail) {
  if (!statusBarItem) {
    return;
  }
  const icons = { ok: '$(check)', error: '$(error)', unknown: '$(circle-outline)' };
  statusBarItem.text = 'GAMA ' + (icons[state] || icons.unknown) + (detail ? ' ' + detail : '');
  statusBarItem.tooltip = 'GAMA harness: ' + state + (detail ? ' (' + detail + ')' : '') + ' - click to test connection';
  statusBarItem.show();
}

// Read-only connection probe: GET /health and GET /session?sid=...
// Token transport rules are enforced by requestJson/openRequest (https or loopback; same-origin redirects only).
async function probeConnection(context) {
  const base = getHarnessUrl();
  const token = await getToken(context);
  assertSafeTokenTransport(base, token);
  const sid = resolveSid(context);
  const health = await requestJson(context, 'GET', '/health', undefined);
  const session = await requestJson(context, 'GET', '/session?sid=' + encodeURIComponent(sid), undefined);
  const healthOk = health.status === 200 && !(health.json && health.json.ok === false);
  const sessionOk = session.status === 200;
  return {
    base: base,
    sid: sid,
    health: health,
    session: session,
    healthOk: healthOk,
    sessionOk: sessionOk,
    ver: describeVersion(health.json)
  };
}

async function cmdTestConnection(context) {
  const out = getOutput();
  try {
    const r = await probeConnection(context);
    out.appendLine(
      '[test] ' + r.base.origin + ' health HTTP ' + r.health.status + ', session HTTP ' + r.session.status +
        ' (sid ' + r.sid + ')' + (r.ver.text ? ' ' + r.ver.text : '')
    );
    const ok = r.healthOk && r.sessionOk;
    setStatusBar(ok ? 'ok' : 'error', r.ver.text || (ok ? 'connected' : 'unhealthy'));
    const msg =
      'GAMA: ' + (ok ? 'connected' : 'problem') + ' - health ' + r.health.status + ', session ' + r.session.status +
      (r.ver.text ? ' (' + r.ver.text + ')' : '');
    if (ok) {
      vscode.window.showInformationMessage(msg);
    } else {
      vscode.window.showWarningMessage(msg);
    }
  } catch (e) {
    out.appendLine('[test error] ' + e.message);
    setStatusBar('error', 'offline');
    vscode.window.showErrorMessage('GAMA: connection test failed: ' + e.message);
  }
}

async function cmdFixedSelectionPrompt(context, question, label) {
  const ctx = collectEditorContext();
  if (!ctx) {
    vscode.window.showWarningMessage('GAMA: no active editor; open a file first');
    return;
  }
  await sendChat(context, buildSelectionPrompt(question, ctx), label);
}

async function cmdSetToken(context) {
  const value = await vscode.window.showInputBox({
    prompt: 'GAMA harness token (stored in VS Code SecretStorage; leave empty to clear)',
    password: true,
    ignoreFocusOut: true
  });
  if (value === undefined) {
    return;
  }
  const trimmed = value.trim();
  if (!trimmed) {
    await context.secrets.delete(TOKEN_SECRET_KEY);
    vscode.window.showInformationMessage('GAMA: token cleared');
    return;
  }
  await context.secrets.store(TOKEN_SECRET_KEY, trimmed);
  vscode.window.showInformationMessage('GAMA: token stored in SecretStorage');
}

function activate(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand('gamacode.chat', () => cmdChat(context)),
    vscode.commands.registerCommand('gamacode.stop', () => cmdStop(context)),
    vscode.commands.registerCommand('gamacode.status', () => cmdStatus(context)),
    vscode.commands.registerCommand('gamacode.setToken', () => cmdSetToken(context)),
    vscode.commands.registerCommand('gamacode.askSelection', () => cmdAskSelection(context)),
    vscode.commands.registerCommand('gamacode.newSession', () => cmdNewSession(context)),
    vscode.commands.registerCommand('gamacode.permissionMode', () => cmdPermissionMode(context)),
    vscode.commands.registerCommand('gamacode.openUi', () => cmdOpenUi()),
    vscode.commands.registerCommand('gamacode.testConnection', () => cmdTestConnection(context)),
    vscode.commands.registerCommand('gamacode.explainSelection', () =>
      cmdFixedSelectionPrompt(context, EXPLAIN_PROMPT, 'Explain selection')
    ),
    vscode.commands.registerCommand('gamacode.findBugsSelection', () =>
      cmdFixedSelectionPrompt(context, FIND_BUGS_PROMPT, 'Find bugs in selection')
    )
  );
  statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  statusBarItem.command = 'gamacode.testConnection';
  context.subscriptions.push(statusBarItem);
  setStatusBar('unknown', 'not tested');
  context.subscriptions.push({
    dispose() {
      if (activeChat && activeChat.req) {
        try {
          activeChat.req.destroy();
        } catch (e) {
          // ignore
        }
      }
      statusBarItem = null;
      if (outputChannel) {
        outputChannel.dispose();
        outputChannel = null;
      }
    }
  });
}

function deactivate() {
  if (activeChat && activeChat.req) {
    try {
      activeChat.req.destroy();
    } catch (e) {
      // ignore
    }
  }
  activeChat = null;
}

module.exports = { activate, deactivate };
