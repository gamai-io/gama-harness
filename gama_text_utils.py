"""Small pure text helpers extracted from gama_harness (folda/otp_mask)."""
from __future__ import annotations
import re


def folda(s):
    return (s.replace(u'\u010d','c').replace(u'\u0107','c').replace(u'\u0161','s')
             .replace(u'\u017e','z').replace(u'\u0111','d'))


def otp_mask(s):
    """OTP_MASK_V1: nikad ne vracaj verifikacijske kodove iz maila — maskiraj u ***.
    OTP_MASK_BOUNDARY_V1: numericke dijelove alfanumerickih ID-eva (TURSKA-2026-ALFA) ne dirati."""
    try:
        x = str(s or "")
        _otp_num_loose = r"(?<![\w/])\d{4,8}(?![\w/])"
        _otp_num = r"(?<![\w/-])\d{4,8}(?![\w/-])"
        # explicit verification/security/auth code phrases may include G-123456 style prefixes
        x = re.sub(r"(?i)((?:verification|verifikacij\w*|security|login|auth)\s*(?:code|kod)\D{0,24})" + _otp_num_loose, r"\1***", x)
        # OTP/PIN/2FA and explicit "kod je/: 123456" / "code: 123456" (word "test"/"za" does not match)
        x = re.sub(r"(?i)((?:\b(?:otp|pin|2fa)\b\s*(?:is|je|:|=|#)?\s*|\b(?:code|kod)\b\s*(?:is|je|:|=|#)\s*|\b(?:code|kod)\b\s+))" + _otp_num, r"\1***", x)
        # "kod za prijavu: 123456" / "your code for X is 123456"
        x = re.sub(r"(?i)(\b(?:code|kod)\b\D{0,24}?(?:is|je|:|=|#)\s*)" + _otp_num, r"\1***", x)
        return x
    except Exception:
        return s
