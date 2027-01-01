"""Extracted from gama_harness (gama_push_send_one); live harness context resolved at call time."""


def push_send_one(harness, sub, payload_obj, vapid):
    """WEBPUSH_RFC8291_V1: aes128gcm + VAPID ES256 using cryptography only."""
    h = harness
    _b64u_dec = h._b64u_dec
    _b64u_enc = h._b64u_enc
    _push_endpoint_ok = h._push_endpoint_ok
    json = h.json
    os = h.os
    import struct as _st, time as _tm, requests as _rq
    from urllib.parse import urlsplit as _us
    from cryptography.hazmat.primitives.asymmetric import ec as _ec
    from cryptography.hazmat.primitives import serialization as _ser, hashes as _hs
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF as _HKDF
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM as _AESGCM
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature as _dss
    endpoint = str((sub or {}).get("endpoint") or "")
    keys = (sub or {}).get("keys") or {}
    if not endpoint or not _push_endpoint_ok(endpoint):
        raise ValueError("invalid or non-public push endpoint")
    p256dh = _b64u_dec(keys.get("p256dh") or "")
    auth = _b64u_dec(keys.get("auth") or "")
    if len(p256dh) != 65 or len(auth) != 16:
        raise ValueError("invalid subscription keys (p256dh/auth)")
    ua_pub = _ec.EllipticCurvePublicKey.from_encoded_point(_ec.SECP256R1(), p256dh)
    eph = _ec.generate_private_key(_ec.SECP256R1())
    as_pub = eph.public_key().public_bytes(_ser.Encoding.X962, _ser.PublicFormat.UncompressedPoint)
    shared = eph.exchange(_ec.ECDH(), ua_pub)
    ikm = _HKDF(algorithm=_hs.SHA256(), length=32, salt=auth,
                info=b"WebPush: info\x00" + p256dh + as_pub).derive(shared)
    salt = os.urandom(16)
    cek = _HKDF(algorithm=_hs.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = _HKDF(algorithm=_hs.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00").derive(ikm)
    pt = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8") + b"\x02"
    ct = _AESGCM(cek).encrypt(nonce, pt, None)
    body = salt + _st.pack(">I", 4096) + bytes([len(as_pub)]) + as_pub + ct
    _u = _us(endpoint)
    aud = "%s://%s" % (_u.scheme, _u.netloc)
    now = int(_tm.time())
    hdr = _b64u_enc(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = _b64u_enc(json.dumps({"aud": aud, "exp": now + 12 * 3600,
                                   "sub": str(vapid.get("sub") or "mailto:admin@gamai.io")},
                                  separators=(",", ":")).encode())
    signing = (hdr + "." + claims).encode("ascii")
    priv = _ser.load_pem_private_key(str(vapid["priv"]).encode("ascii"), password=None)
    der = priv.sign(signing, _ec.ECDSA(_hs.SHA256()))
    r, sg = _dss(der)
    sig = r.to_bytes(32, "big") + sg.to_bytes(32, "big")
    jwt_tok = hdr + "." + claims + "." + _b64u_enc(sig)
    headers = {"Authorization": "vapid t=%s, k=%s" % (jwt_tok, vapid["pub"]), "TTL": "86400",
               "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "Urgency": "normal"}
    resp = _rq.post(endpoint, data=body, headers=headers, timeout=10, allow_redirects=False)
    return resp.status_code in (200, 201, 202), int(resp.status_code), ""  # no response-body echo (SSRF/info leak guard)


