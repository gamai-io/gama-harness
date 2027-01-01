"""Extracted from gama_harness (gama_update_write_script); live harness context resolved at call time."""


def update_write_script(harness, tempdir, bundle_dir, inst_dir, platform):
    """Write the platform updater that runs after this process exits, replaces app files
    (preserving config.env / providers.json / sessions) and restarts the app."""
    h = harness
    _update_ps_quote = h._update_ps_quote
    _update_sh_quote = h._update_sh_quote
    os = h.os
    if platform == "windows":
        _ps = os.path.join(tempdir, "gamacode_update.ps1")
        _skip_xf = "config.env providers.json harness.json hosts.json _sessions.json _sessions_meta.json _session_owners.json _session.db harness.log"
        _lines = [
            "$ErrorActionPreference = 'SilentlyContinue'",
            "Start-Sleep -Seconds 2",
            "$procId = %d" % int(os.getpid()),
            "Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue",
            "for ($i = 0; $i -lt 30; $i++) { if (-not (Get-Process -Id $procId -ErrorAction SilentlyContinue)) { break }; Start-Sleep -Milliseconds 500 }",
            "$src = " + _update_ps_quote(bundle_dir),
            "$dst = " + _update_ps_quote(inst_dir),
            "$rc = Start-Process -FilePath 'robocopy.exe' -ArgumentList (@($src, $dst, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:2', '/W:1', '/XF') + (" + _update_ps_quote(_skip_xf) + " -split ' ')) -Wait -PassThru -WindowStyle Hidden",
            "if (-not $rc -or $rc.ExitCode -ge 8) {",
            "  $skip = @('config.env','providers.json','harness.json','hosts.json','_sessions.json','_sessions_meta.json','_session_owners.json','_session.db','harness.log')",
            "  Get-ChildItem -LiteralPath $src -Force | Where-Object { $skip -notcontains $_.Name } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $dst -Recurse -Force }",
            "}",
            "if (Test-Path (Join-Path $dst 'favicon.ico')) { Copy-Item (Join-Path $dst 'favicon.ico') (Join-Path $dst 'app.ico') -Force }",
            "$exe = Join-Path $dst 'gamacode.exe'",
            "if (Test-Path $exe) { Start-Process -FilePath $exe -WorkingDirectory $env:USERPROFILE -WindowStyle Hidden } else { Start-Process -FilePath (Join-Path $dst 'GAMACODE-App.exe') -WorkingDirectory $dst }",
            "Start-Sleep -Seconds 2",
            "Remove-Item -LiteralPath " + _update_ps_quote(tempdir) + " -Recurse -Force",
        ]
        with open(_ps, "w", encoding="utf-8-sig") as _f:
            _f.write("\r\n".join(_lines) + "\r\n")
        return _ps
    _sh = os.path.join(tempdir, "gamacode_update.sh")
    _lines = [
        "#!/bin/sh",
        "sleep 2",
        "PID=%d" % int(os.getpid()),
        "kill \"$PID\" 2>/dev/null",
        "i=0",
        "while kill -0 \"$PID\" 2>/dev/null && [ $i -lt 10 ]; do sleep 0.3; i=$((i+1)); done",
        "kill -9 \"$PID\" 2>/dev/null",
        "SRC=" + _update_sh_quote(bundle_dir),
        "DST=" + _update_sh_quote(inst_dir),
        "[ -x \"$SRC/gamacode\" ] || exit 1",
        "for f in \"$SRC\"/* \"$SRC\"/.[!.]*; do",
        "  [ -e \"$f\" ] || continue",
        "  b=$(basename \"$f\")",
        "  case \"$b\" in config.env|providers.json|harness.json|hosts.json|_sessions.json|_sessions_meta.json|_session_owners.json|_session.db|harness.log) continue;; esac",
        "  cp -a \"$f\" \"$DST/\" 2>/dev/null",
        "done",
        "chmod +x \"$DST/gamacode\" 2>/dev/null",
        "cd \"$HOME\" 2>/dev/null || cd \"$DST\"",
        "nohup \"$DST/gamacode\" >/dev/null 2>&1 &",
        "sleep 2",
        "rm -rf " + _update_sh_quote(tempdir) + " 2>/dev/null",
    ]
    with open(_sh, "w", encoding="utf-8", newline="\n") as _f:
        _f.write("\n".join(_lines) + "\n")
    try:
        os.chmod(_sh, 0o755)
    except Exception:
        pass
    return _sh


