"""Extracted from gama_harness (_push_vapid_keys) into gama_core.integrations.push_vapid_keys; live harness context resolved at call time."""


def _push_vapid_keys(harness):
    """WEBPUSH_VAPID_V1: persistent P-256 VAPID keypair in private state dir."""
    h = harness
    _PUSH_LOCK = h._PUSH_LOCK
    _PUSH_VAPID_FILE = h._PUSH_VAPID_FILE
    _b64u_enc = h._b64u_enc
    json = h.json
    os = h.os
    try:
        with _PUSH_LOCK:
            if os.path.isfile(_PUSH_VAPID_FILE):
                with open(_PUSH_VAPID_FILE, "r", encoding="utf-8") as _f:
                    _d = json.load(_f)
                if isinstance(_d, dict) and _d.get("priv") and _d.get("pub"):
                    return _d
            from cryptography.hazmat.primitives.asymmetric import ec as _ec
            from cryptography.hazmat.primitives import serialization as _ser
            _priv = _ec.generate_private_key(_ec.SECP256R1())
            _pem = _priv.private_bytes(_ser.Encoding.PEM, _ser.PrivateFormat.PKCS8, _ser.NoEncryption()).decode("ascii")
            _pub = _b64u_enc(_priv.public_key().public_bytes(_ser.Encoding.X962, _ser.PublicFormat.UncompressedPoint))
            _d = {"priv": _pem, "pub": _pub, "sub": "mailto:admin@gamai.io"}
            _tmp = _PUSH_VAPID_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_d, _f)
            try:
                os.chmod(_tmp, 0o600)
            except Exception:
                pass
            os.replace(_tmp, _PUSH_VAPID_FILE)
            return _d
    except Exception:
        return None

