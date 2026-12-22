# -*- coding: utf-8 -*-
"""GAMA SSH modul (Windows, Python 3.12) — ugrađeni SSH preko paramiko."""
import base64, json, os, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import paramiko
    HAVE_PARAMIKO = True
except Exception:
    paramiko = None
    HAVE_PARAMIKO = False

HERE = os.path.dirname(os.path.abspath(__file__))
HOSTS_FILE = os.path.join(HERE, "hosts.json")
KNOWN_HOSTS_FILE = os.path.join(HERE, "known_hosts")
KEY_DIRS = [os.path.expanduser("~/.ssh"), "/opt/gama-harness/.ssh"]

DEFAULT_HOSTS = {}


class SSHError(Exception):
    pass


def _base64_complete(raw):
    """BASE64_TRUNCATION_GUARD_V1: je li `base64 -w0` izlaz potpun (dekodira se bez greske)?"""
    try:
        _b = b"".join(bytes(raw).split())
        if not _b:
            return False
        if len(_b) % 4 != 0:
            return False
        base64.b64decode(_b, validate=True)
        return True
    except Exception:
        return False


def load_hosts(path=HOSTS_FILE):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and data:
                return data
        except Exception:
            pass
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(DEFAULT_HOSTS, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return dict(DEFAULT_HOSTS)


def _resolve_key_path(key):
    if not key:
        return None
    if os.path.isabs(key) and os.path.exists(key):
        return key
    for base in KEY_DIRS:
        c = os.path.join(base, key)
        if os.path.exists(c):
            return c
    return key


def _make_socks(socks_str, dest_host, dest_port, timeout=15):
    try:
        import socks as _socks
    except Exception:
        raise SSHError("PySocks nije instaliran (potreban za socks)")
    phost, pport = socks_str.rsplit(":", 1)
    s = _socks.socksocket()
    s.set_proxy(_socks.SOCKS5, phost, int(pport))
    s.settimeout(timeout)
    s.connect((dest_host, dest_port))
    return s


def _shell_cmd(host, command):
    os_name = str(host.get("os", "linux")).lower()
    shell = str(host.get("shell", "bash")).lower()
    if os_name == "windows":
        if shell == "powershell":
            return "powershell -NoProfile -EncodedCommand %s" % base64.b64encode(command.encode("utf-16-le")).decode("ascii")
        return 'cmd /c "%s"' % command
    return "bash -lc '%s'" % command.replace("'", "'\\''")


class SSHPool(object):
    def __init__(self, hosts=None, hosts_file=HOSTS_FILE, known_hosts=KNOWN_HOSTS_FILE):
        self._hosts = hosts if hosts is not None else load_hosts(hosts_file)
        self._clients = {}
        self._locks = {}
        self._guard = threading.Lock()
        self._known_hosts = known_hosts

    def _lock_for(self, alias):
        with self._guard:
            lk = self._locks.get(alias)
            if lk is None:
                lk = threading.RLock()
                self._locks[alias] = lk
            return lk

    def host(self, alias):
        h = self._hosts.get(alias)
        if not h:
            raise SSHError("nepoznat alias: %s" % alias)
        return h

    def aliases(self):
        return list(self._hosts.keys())

    def _raw_connect(self, alias):
        h = self.host(alias)
        host, port, user = h.get("host"), int(h.get("port", 22)), h.get("user")
        key = _resolve_key_path(h.get("key"))
        passphrase = os.environ.get("GAMA_SSH_PASSPHRASE") or None
        sock = _make_socks(h["socks"], host, port, timeout=15) if h.get("socks") else None
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.load_system_host_keys()
            if self._known_hosts and os.path.exists(self._known_hosts):
                client.load_host_keys(self._known_hosts)
        except Exception:
            pass
        client.connect(hostname=host, port=port, username=user, key_filename=key, passphrase=passphrase,
                       look_for_keys=False, allow_agent=False, sock=sock, timeout=15, banner_timeout=20, auth_timeout=20)
        tr = client.get_transport()
        if tr is not None:
            tr.set_keepalive(30)
        return client

    def _client(self, alias):
        with self._lock_for(alias):
            client = self._clients.get(alias)
            if client is not None:
                tr = client.get_transport()
                if tr is not None and tr.is_active():
                    return client
                try:
                    client.close()
                except Exception:
                    pass
            client = self._raw_connect(alias)
            self._clients[alias] = client
            return client

    def _invalidate(self, alias):
        with self._lock_for(alias):
            c = self._clients.pop(alias, None)
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass

    def connect(self, alias, force=False):
        if not HAVE_PARAMIKO:
            raise SSHError("paramiko nije instaliran")
        if force:
            self._invalidate(alias)
        return self._client(alias)

    def _run(self, client, shell_cmd, timeout):
        """SSH_DRAIN_FIX_20261203 (REGRESSION FIX): ranije se izlaz mogao tiho isjeci.

        Zasto je stari kod bio pogresan:
          * `if exit_status_ready() and not recv_ready(): break` - status stigne PRIJE zadnjih
            podataka iz mreze -> petlja izadje sa djelimicnim stdout-om (base64 pull u gama_offer
            je sekao PDF na 73728/49152/0 bajtova), a `exec()` je vracao ok=True, exit=0.
          * pod opterecenjem (2+ istovremena ponuda zahtjeva) `recv_exit_status()` je mogao vratiti
            0 iako je kanal izgledao "closed"-ish.
        Sada: citaj dok kanal ne posalje EOF, pa i onda isprazni bafer, pa tek onda uzmi status.
        Samo pravi izlazni kod 0 znaci ok.
        """
        chan = client.get_transport().open_session(timeout=timeout)
        status = None
        try:
            chan.settimeout(timeout)
            chan.exec_command(shell_cmd)
            out, err = bytearray(), bytearray()
            deadline = time.time() + timeout
            while True:
                moved = False
                if chan.recv_ready():
                    out += chan.recv(65536); moved = True
                if chan.recv_stderr_ready():
                    err += chan.recv_stderr(65536); moved = True
                if chan.status_event.is_set() or chan.exit_status_ready():
                    status = chan.recv_exit_status()
                # EOF (kanal zatvoren) + ispraznjeni baferi = gotovo
                if (chan.eof_received or chan.closed) and not chan.recv_ready() and not chan.recv_stderr_ready():
                    break
                if time.time() > deadline:
                    raise SSHError("ssh: timeout poslije %ss (kanal nije dao EOF)" % timeout)
                if not moved:
                    time.sleep(0.01)
            # finalni drain (podaci koji su stigli paralelno sa EOF)
            while chan.recv_ready():
                out += chan.recv(65536)
            while chan.recv_stderr_ready():
                err += chan.recv_stderr(65536)
            if status is None:
                status = chan.recv_exit_status()
            # BASE64_TRUNCATION_GUARD_V1: prekinut `base64 -w0` prenos nije valjan base64 ili nije
            # potpun -> nikad ok. (Prazan izlaz je legitiman; validira se samo neprazan.)
            if "base64" in shell_cmd and out.strip():
                if not _base64_complete(bytes(out).strip()):
                    raise SSHError("ssh: base64 izlaz skracen (%d B) - prekinut prenos" % len(bytes(out).strip()))
            return status, bytes(out), bytes(err)
        finally:
            try:
                chan.close()
            except Exception:
                pass

    def exec(self, alias, command, timeout=30):
        if not HAVE_PARAMIKO:
            return {"ok": False, "err": "paramiko nije instaliran"}
        t0 = time.time(); last = None
        for attempt in (0, 1):
            try:
                client = self._client(alias)
                rc, out, err = self._run(client, _shell_cmd(self.host(alias), command), timeout)
                # SSH_BAD_EXIT_V1: -1 = nepoznat izlaz (kanal nije dao status) -> ne tvrdi ok
                return {"ok": rc == 0, "exit": rc, "stdout": out.decode("utf-8", "replace"),
                        "stderr": err.decode("utf-8", "replace"), "ms": int((time.time() - t0) * 1000)}
            except Exception as e:
                last = e; self._invalidate(alias)
        return {"ok": False, "err": str(last), "ms": int((time.time() - t0) * 1000)}

    def put(self, alias, local, remote, timeout=60):
        if not HAVE_PARAMIKO:
            return {"ok": False, "err": "paramiko nije instaliran"}
        try:
            client = self._client(alias)
            sftp = client.open_sftp()
            try:
                sftp.get_channel().settimeout(timeout); sftp.put(local, remote)
            finally:
                sftp.close()
            return {"ok": True}
        except Exception as e:
            self._invalidate(alias)
            return {"ok": False, "err": str(e)}

    def get(self, alias, remote, local, timeout=60):
        if not HAVE_PARAMIKO:
            return {"ok": False, "err": "paramiko nije instaliran"}
        try:
            client = self._client(alias)
            sftp = client.open_sftp()
            try:
                sftp.get_channel().settimeout(timeout); sftp.get(remote, local)
            finally:
                sftp.close()
            return {"ok": True}
        except Exception as e:
            self._invalidate(alias)
            return {"ok": False, "err": str(e)}

    def fanout(self, aliases, command, timeout=60, max_workers=None):
        aliases = list(aliases)
        if not aliases:
            return {}
        mw = max_workers or min(len(aliases), 8)
        res = {}
        with ThreadPoolExecutor(max_workers=mw) as ex:
            futs = {ex.submit(self.exec, a, command, timeout): a for a in aliases}
            for fut in as_completed(futs):
                a = futs[fut]
                try:
                    res[a] = fut.result()
                except Exception as e:
                    res[a] = {"ok": False, "err": str(e)}
        return res


if __name__ == "__main__":
    pool = SSHPool()
    print(json.dumps(pool.exec("oracle", "uptime"), ensure_ascii=False, indent=2))
