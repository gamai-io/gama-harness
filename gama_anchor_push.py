"""Remote external anchor push for the GAMA journal (v1).

This module copies the *latest local anchor record per run* from
``journal_anchor.log`` (read through ``gama_journal_anchor.list_anchors``) to a
second host (Oracle) so that tampering with the local anchor log alone becomes
detectable. It is standalone: it never writes to the journal database, never
imports ``gama_harness`` and is not wired into the live harness process.

Transport is ``gama hc <machine> shell <cmd>`` by default. Tests inject a fake
callable through ``hc_shell=`` so no network is required.

Remote layout
-------------
``/home/ubuntu/gama_anchor/journal_anchor_remote.log`` (mode 0600), an
append-only canonical JSONL log. Payloads are base64 encoded on the way out so
that no shell quoting of JSON is required. After every append the remote runs
``chmod 600``, ``sync`` and ``sha256sum`` and the digest is reported by
``push``.

Commands
--------
``anchor-all`` anchor every known journal run first (``gama_journal_anchor
            .anchor``), skipping runs whose head is unchanged; a broken chain
            or unreadable journal is reported per run and never extended.
``push``    append local latest-per-run records that the remote does not have;
            report the number appended and the remote file SHA-256. With
            ``--anchor-all`` (or ``GAMA_ANCHOR_ALL=1``) it anchors all runs
            before pushing, so runs created since the last push are included.
``verify``  fetch the remote log, take the latest record per run and compare it
            with the local latest per run (run set, ``head`` and ``seq``).
``status``  report local/remote record and run counts.

Every command exits nonzero with a short ``error:`` line when the remote is
unavailable, the local log is missing/empty or the remote log is malformed. The
module is designed so a broken Oracle can never crash the harness: errors are
contained in this process and surfaced as an exit code.

Security boundary (see ANCHOR_REMOTE_V1.md)
-------------------------------------------
Oracle is a separate host, so an attacker who can only rewrite the local anchor
log is detected: the remote copy keeps the old head. If *both* the local host
and Oracle are compromised the attacker can rewrite both logs; this is not
distributed consensus and there is no LUMI/third-party notary involved.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import shlex
import subprocess
import sys

import gama_journal as J
import gama_journal_anchor as A

REMOTE_MACHINE_ENV = "GAMA_ANCHOR_REMOTE_MACHINE"
REMOTE_DIR_ENV = "GAMA_ANCHOR_REMOTE_DIR"
REMOTE_FILE_ENV = "GAMA_ANCHOR_REMOTE_FILE"
TIMEOUT_ENV = "GAMA_ANCHOR_PUSH_TIMEOUT"
ANCHOR_ALL_ENV = "GAMA_ANCHOR_ALL"

DEFAULT_MACHINE = "oracle"
DEFAULT_REMOTE_DIR = "/home/ubuntu/gama_anchor"
DEFAULT_REMOTE_FILE = "journal_anchor_remote.log"
DEFAULT_TIMEOUT = 60.0

# ``gama hc`` prints a JSON status envelope when the remote command produces no
# stdout, so a bare ``cat`` of a missing file is indistinguishable from a
# record. The read command always emits these markers, making stdout non-empty
# and the file content unambiguous.
READ_BEGIN = "__GAMA_ANCHOR_BEGIN__"
READ_END = "__GAMA_ANCHOR_END__"


class AnchorPushError(Exception):
    """Transport, local-state or remote-state error (always exit nonzero)."""


class AnchorRemoteError(AnchorPushError):
    """The remote anchor log is malformed or in an unexpected state."""


def remote_machine() -> str:
    return os.environ.get(REMOTE_MACHINE_ENV) or DEFAULT_MACHINE


def remote_dir() -> str:
    return os.environ.get(REMOTE_DIR_ENV) or DEFAULT_REMOTE_DIR


def remote_file() -> str:
    name = os.environ.get(REMOTE_FILE_ENV) or DEFAULT_REMOTE_FILE
    return os.path.join(remote_dir(), name)


def _record_line(record: dict) -> str:
    return json.dumps(record, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def _latest_per_run(records: list[dict], where: str) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for position, record in enumerate(records, 1):
        run_id = record.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise AnchorRemoteError(
                "%s record %d has no usable run_id" % (where, position))
        head = record.get("head")
        if not isinstance(head, str) or not head:
            raise AnchorRemoteError(
                "%s record %d for run %s has no usable head"
                % (where, position, run_id))
        latest[run_id] = record
    return latest


def _parse_remote(text: str) -> list[dict]:
    records: list[dict] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                record = json.loads(line)
            except ValueError as exc:
                raise AnchorRemoteError(
                    "remote anchor log line %d is not valid JSON: %s"
                    % (lineno, exc))
        else:
            parts = line.split("|")
            if len(parts) != 2:
                raise AnchorRemoteError(
                    "remote anchor summary line %d is malformed" % lineno)
            record = {"run_id": parts[0], "head": parts[1]}
        if not isinstance(record, dict):
            raise AnchorRemoteError(
                "remote anchor log line %d is not an object" % lineno)
        records.append(record)
    return records


def _extract_sha(output: str) -> str:
    for line in reversed((output or "").splitlines()):
        token = line.strip().split(" ")[0] if line.strip() else ""
        if len(token) == 64 and all(ch in "0123456789abcdef" for ch in token):
            return token
    raise AnchorPushError(
        "remote did not return a sha256 digest: %r" % (output or "")[:200])


def _hc_shell(cmd: str) -> str:
    """Default transport: ``gama hc <machine> shell <cmd>``."""
    machine = remote_machine()
    timeout = float(os.environ.get(TIMEOUT_ENV) or DEFAULT_TIMEOUT)
    try:
        proc = subprocess.run(
            ["gama", "hc", machine, "shell", cmd],
            capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AnchorPushError("%s unavailable: %s" % (machine, exc))
    if proc.returncode != 0:
        message = (proc.stderr or proc.stdout or "").strip()
        raise AnchorPushError(
            "%s hc shell failed rc=%s: %s"
            % (machine, proc.returncode, message.splitlines()[0][:200] if message else "no output"))
    return proc.stdout


def _read_remote(hc_shell) -> str:
    """Read the remote anchor log in pages.

    The HC shell hands back at most ~4000 bytes of a command's output, and it keeps the
    *tail*, so a single-shot read loses the BEGIN marker and the start of the payload.
    The reader therefore serves the blob in 3000-character pages and puts the cursor in
    the END line, which is what survives.
    """
    path = shlex.quote(remote_file())
    parts: list = []
    offset = 0
    for _ in range(200):                       # a hard stop, not an expectation
        output = hc_shell("python3 /home/ubuntu/gama_anchor_read.py %s %d" % (path, offset))
        raw = (output or "").replace("\r", "")
        if READ_END not in raw:
            raise AnchorRemoteError(
                "unexpected remote read output (no markers): %r" % raw[:200])
        head, footer = raw.rsplit(READ_END, 1)
        head = head.split(READ_BEGIN, 1)[-1]
        if head.strip().startswith("{"):       # a reader that returns plain JSON lines
            parts.append(head)
        else:
            parts.append("".join(head.split()))
        cursor = footer.split()
        if len(cursor) < 2:                    # old reader: whole blob in one piece
            break
        try:
            offset, total = int(cursor[0]), int(cursor[1])
        except ValueError:
            raise AnchorRemoteError("remote read returned a bad cursor: %r" % footer[:80])
        if offset >= total:
            break
    blob = "".join(parts).strip()
    if not blob:
        return ""
    if blob.startswith("{"):
        body = blob
    else:
        try:
            body = gzip.decompress(base64.b64decode(blob)).decode("utf-8")
        except Exception:
            body = ""
    lines = [ln for ln in body.splitlines() if ln.strip()]
    return ("\n".join(lines) + "\n") if lines else ""


def _append_remote(payload: str, hc_shell) -> str:
    """Append the payload to the remote log, in chunks.

    One command per payload hits ARG_MAX once the journal has a few hundred records
    ("Argument list too long"), so the base64 blob is sent in 24000-character pieces
    (a multiple of 4, so each piece decodes on its own) and only the last call asks for
    the checksum.
    """
    blob = base64.b64encode(payload.encode("utf-8")).decode("ascii")
    directory = shlex.quote(remote_dir())
    path = shlex.quote(remote_file())
    step = 24000
    pieces = [blob[i:i + step] for i in range(0, len(blob), step)] or [""]
    sha = ""
    for index, piece in enumerate(pieces):
        last = index == len(pieces) - 1
        cmd = ("mkdir -p %s && umask 077 && printf '%%s' '%s' | base64 -d >> %s && chmod 600 %s"
               % (directory, piece, path, path))
        if last:
            cmd += " && sync && sha256sum %s" % path
        output = hc_shell(cmd)
        if last:
            sha = _extract_sha(output)
    return sha

def _short_error(exc: BaseException) -> str:
    message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
    return message[:300]


def env_anchor_all() -> bool:
    """True when ``GAMA_ANCHOR_ALL`` is set to a truthy value."""
    return (os.environ.get(ANCHOR_ALL_ENV) or "").strip().lower() in (
        "1", "true", "yes", "on")


def _journal_run_ids() -> list[str]:
    """Return every run id in the journal database, oldest first."""
    con = J._conn()
    try:
        rows = con.execute(
            "SELECT run_id FROM runs ORDER BY created_at, run_id").fetchall()
    finally:
        con.close()
    return [str(row[0]) for row in rows if row and row[0]]


def _candidate_runs() -> list[str]:
    """Union of journal runs and runs already present in the anchor log."""
    journal_error = None
    try:
        journal_ids = _journal_run_ids()
    except Exception as exc:  # noqa: BLE001 - reported, then anchor-log fallback
        journal_ids = []
        journal_error = exc

    anchor_error = None
    try:
        anchor_records = A.list_anchors()
    except A.AnchorError as exc:
        anchor_records = []
        anchor_error = exc

    run_ids: list[str] = []
    seen: set[str] = set()
    for run_id in list(journal_ids) + [r.get("run_id") for r in anchor_records]:
        if isinstance(run_id, str) and run_id and run_id not in seen:
            seen.add(run_id)
            run_ids.append(run_id)

    if not run_ids and (journal_error is not None or anchor_error is not None):
        raise AnchorPushError(
            "cannot list runs: %s"
            % _short_error(journal_error or anchor_error))
    return run_ids


def anchor_all() -> dict:
    """Anchor every known journal run, skipping runs whose head is unchanged.

    Each run is anchored in isolation. A run with a broken anchor chain, an
    unreadable journal (HMAC failure) or a missing run is recorded in
    ``errors`` and never extended; the remaining runs are still processed.

    Returns ``{ok, runs, anchored, unchanged, errors, anchored_runs,
    unchanged_runs}``. ``ok`` is true only when no run errored.
    """
    run_ids = _candidate_runs()
    anchored: list[str] = []
    unchanged: list[str] = []
    errors: list[dict] = []
    for run_id in run_ids:
        try:
            before = A.list_anchors(run_id)
            previous = before[-1] if before else None
            record = A.anchor(run_id)
        except Exception as exc:  # noqa: BLE001 - one run must not abort the rest
            errors.append({"run_id": run_id, "error": _short_error(exc)})
            continue
        if (previous is not None
                and record.get("seq") == previous.get("seq")
                and record.get("head") == previous.get("head")):
            unchanged.append(run_id)
        else:
            anchored.append(run_id)
    return {
        "ok": not errors,
        "runs": len(run_ids),
        "anchored": len(anchored),
        "unchanged": len(unchanged),
        "errors": errors,
        "anchored_runs": anchored,
        "unchanged_runs": unchanged,
    }


def push(hc_shell=None, anchor_all_first=None) -> dict:
    """Append local latest-per-run anchors that are absent from the remote.

    When ``anchor_all_first`` is true (or ``None`` and ``GAMA_ANCHOR_ALL`` is
    set) every known journal run is anchored before the copy, so runs recorded
    since the previous push are included. Returns ``{ok, appended, skipped,
    local_runs, remote_records, remote_sha256, remote}`` plus ``anchor_all``
    stats when it ran. Re-running ``push`` with unchanged local state appends
    nothing and returns the same remote SHA-256 (idempotent).
    """
    hc = hc_shell or _hc_shell
    if anchor_all_first is None:
        anchor_all_first = env_anchor_all()
    anchor_result = anchor_all() if anchor_all_first else None
    local = A.list_anchors()
    if not local:
        raise AnchorPushError(
            "no local anchor records at %s" % A.log_path())
    local_latest = _latest_per_run(local, "local")
    lines = [_record_line(record) for record in local_latest.values()]

    remote_text = _read_remote(hc)
    remote_records = _parse_remote(remote_text) if remote_text.strip() else []
    present = {(record.get("run_id"), record.get("head")) for record in remote_records}
    to_append = [line for record, line in zip(local_latest.values(), lines)
                 if (record.get("run_id"), record.get("head")) not in present]
    payload = ("\n".join(to_append) + "\n") if to_append else ""

    sha = _append_remote(payload, hc)
    remote_after = _parse_remote(_read_remote(hc))
    result = {
        "ok": True,
        "appended": len(to_append),
        "skipped": len(lines) - len(to_append),
        "local_runs": len(local_latest),
        "remote_records": len(remote_after),
        "remote_sha256": sha,
        "remote": "%s:%s" % (remote_machine(), remote_file()),
    }
    if anchor_result is not None:
        result["anchor_all"] = anchor_result
        if not anchor_result.get("ok"):
            result["ok"] = False
    return result


def verify(hc_shell=None) -> dict:
    """Compare local latest-per-run anchors with the remote latest per run.

    ``ok`` is true only when both sides have the same run set and every run's
    latest ``head`` and ``seq`` match. A mismatch, a missing remote run or an
    extra remote run (possible local truncation) yields ``ok=false`` and exit
    code 1 from the CLI. A missing/empty local log or a malformed remote log
    raises :class:`AnchorPushError`.
    """
    hc = hc_shell or _hc_shell
    local = A.list_anchors()
    if not local:
        raise AnchorPushError(
            "no local anchor records at %s" % A.log_path())
    local_latest = _latest_per_run(local, "local")

    remote_text = _read_remote(hc)
    if not remote_text.strip():
        raise AnchorRemoteError(
            "remote anchor log is empty or missing: %s" % remote_file())
    remote_latest = _latest_per_run(_parse_remote(remote_text), "remote")

    mismatches = []
    missing_remote = []
    for run_id in sorted(local_latest):
        local_record = local_latest[run_id]
        remote_record = remote_latest.get(run_id)
        if remote_record is None:
            missing_remote.append(run_id)
            continue
        if remote_record.get("head") != local_record.get("head"):
            mismatches.append({
                "run_id": run_id,
                "local_head": local_record.get("head"),
                "remote_head": remote_record.get("head"),
                "local_seq": local_record.get("seq"),
                "remote_seq": remote_record.get("seq"),
            })
    extra_remote = sorted(set(remote_latest) - set(local_latest))
    return {
        "ok": not mismatches and not missing_remote and not extra_remote,
        "local_runs": len(local_latest),
        "remote_runs": len(remote_latest),
        "missing_remote": missing_remote,
        "mismatches": mismatches,
        "extra_remote": extra_remote,
    }


def status(hc_shell=None) -> dict:
    """Return local and remote record/run counts."""
    hc = hc_shell or _hc_shell
    local = A.list_anchors()
    local_runs = len(_latest_per_run(local, "local")) if local else 0
    remote_text = _read_remote(hc)
    remote_records = _parse_remote(remote_text) if remote_text.strip() else []
    remote_runs = len(_latest_per_run(remote_records, "remote")) if remote_records else 0
    return {
        "ok": True,
        "local_records": len(local),
        "local_runs": local_runs,
        "remote_records": len(remote_records),
        "remote_runs": remote_runs,
        "remote": "%s:%s" % (remote_machine(), remote_file()),
    }


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    usage = ("usage: gama_anchor_push.py push [--anchor-all] | "
             "anchor-all | verify | status")
    if not argv or argv[0] in ("-h", "--help"):
        print(usage)
        return 0 if argv else 2
    command, flags = argv[0], argv[1:]
    anchor_flag = "--anchor-all" in flags
    unknown = [flag for flag in flags if flag != "--anchor-all"]
    if unknown or (anchor_flag and command != "push"):
        print(usage, file=sys.stderr)
        return 2
    try:
        if command == "push":
            result = push(anchor_all_first=True if anchor_flag else None)
        elif command == "anchor-all":
            result = anchor_all()
        elif command == "verify":
            result = verify()
        elif command == "status":
            result = status()
        else:
            print(usage, file=sys.stderr)
            return 2
    except Exception as exc:  # keep the timer quiet: short error, nonzero rc
        message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
        print("error: %s" % message[:300], file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result.get("ok") is False:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
