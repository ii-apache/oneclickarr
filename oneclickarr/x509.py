"""Makes certificates with the OpenSSL that Python itself brings along (libcrypto), so no other program or website is needed.

A home gets one authority of its own (the home key). It may only vouch for addresses in a home, never for a website, and that is written
into it: a device that trusts it can't be fooled about a bank with it.
"""
import ctypes
import ctypes.util
import datetime
import hashlib
import ipaddress
import os
import re
import secrets
import ssl
import struct

P, I, L = ctypes.c_void_p, ctypes.c_int, ctypes.c_long
ENDINGS = ("home", "home.arpa", "lan", "internal", "local", "localdomain", "localhost", "ts.net")
RANGES = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10", "127.0.0.0/8")
RANGES6 = ("fc00::/7", "fe80::/10", "::1/128")
_lib = None


def lib():
    global _lib
    if _lib is None:
        one = ctypes.CDLL(next((n for n in ("libcrypto.so.3", ctypes.util.find_library("crypto")) if n and _opens(n)), "libcrypto.so.3"))
        for name, back, *takes in (
                ("EVP_PKEY_Q_keygen", P, P, P, ctypes.c_char_p), ("EVP_PKEY_free", None, P), ("X509_new", P), ("X509_free", None, P), ("X509_set_version", I, P, L), ("X509_get_serialNumber", P, P),
                ("BN_bin2bn", P, ctypes.c_char_p, I, P), ("BN_to_ASN1_INTEGER", P, P, P), ("BN_free", None, P), ("X509_getm_notBefore", P, P), ("X509_getm_notAfter", P, P), ("ASN1_TIME_set_string_X509", I, P, ctypes.c_char_p), ("X509_set_pubkey", I, P, P),
                ("X509_get_subject_name", P, P), ("X509_NAME_add_entry_by_txt", I, P, ctypes.c_char_p, I, ctypes.c_char_p, I, I, I), ("X509_set_issuer_name", I, P, P), ("X509V3_set_ctx", None, P, P, P, P, P, I), ("X509V3_EXT_conf_nid", P, P, P, I, ctypes.c_char_p),
                ("OBJ_sn2nid", I, ctypes.c_char_p), ("X509_add_ext", I, P, P, I), ("X509_EXTENSION_free", None, P), ("X509_sign", I, P, P, P), ("EVP_sha256", P), ("BIO_new", P, P), ("BIO_s_mem", P), ("BIO_free", I, P), ("BIO_new_mem_buf", P, ctypes.c_char_p, I),
                ("BIO_ctrl", L, P, I, L, P), ("BIO_read", I, P, ctypes.c_char_p, I), ("PEM_write_bio_X509", I, P, P), ("PEM_write_bio_PKCS8PrivateKey", I, P, P, P, P, I, P, P), ("PEM_read_bio_X509", P, P, P, P, P), ("PEM_read_bio_PrivateKey", P, P, P, P, P),
                ("X509_check_private_key", I, P, P), ("ERR_get_error", ctypes.c_ulong), ("ERR_error_string_n", None, ctypes.c_ulong, ctypes.c_char_p, ctypes.c_size_t)):
            f = getattr(one, name)
            f.restype, f.argtypes = back, takes
        _lib = one
    return _lib


def _opens(name):
    try:
        return ctypes.CDLL(name)
    except OSError:
        return None


class Broken(Exception):
    """OpenSSL did not do it."""


def need(got):
    if not got:
        text, last = ctypes.create_string_buffer(200), 0
        while code := lib().ERR_get_error():
            last = code
        lib().ERR_error_string_n(last, text, 200)
        raise Broken(text.value.decode(errors="replace"))
    return got


def _read(bio):
    out, piece = b"", ctypes.create_string_buffer(8192)
    while (n := lib().BIO_read(bio, piece, 8192)) > 0:
        out += piece.raw[:n]
    return out


def _pem(how):
    bio = need(lib().BIO_new(lib().BIO_s_mem()))
    try:
        need(how(bio) == 1)
        return _read(bio)
    finally:
        lib().BIO_free(bio)


def _load(read, pem):
    bio = need(lib().BIO_new_mem_buf(pem, len(pem)))
    try:
        return need(read(bio, None, None, None))
    finally:
        lib().BIO_free(bio)


def _make(name, days, extras, signer=None):
    """(certificate, key) as PEM text. extras: [(kind, text, must be understood)]. signer: (certificate, key) of the authority, or it signs itself."""
    c, own, cert, by_cert, by_key = lib(), None, None, None, None
    try:
        own = need(c.EVP_PKEY_Q_keygen(None, None, b"EC", ctypes.c_char_p(b"P-256")))
        cert = need(c.X509_new())
        c.X509_set_version(cert, 2)
        number = secrets.token_bytes(16)
        number = bytes([number[0] & 0x7F | 0x40]) + number[1:]  # always positive and always as long
        big = need(c.BN_bin2bn(number, len(number), None))
        need(c.BN_to_ASN1_INTEGER(big, c.X509_get_serialNumber(cert)))
        c.BN_free(big)
        now = datetime.datetime.now(datetime.UTC)
        for spot, at in ((c.X509_getm_notBefore(cert), now - datetime.timedelta(days=1)), (c.X509_getm_notAfter(cert), now + datetime.timedelta(days=days))):  # a day early: some clocks are late
            need(c.ASN1_TIME_set_string_X509(spot, at.strftime("%Y%m%d%H%M%SZ").encode()))
        need(c.X509_set_pubkey(cert, own))
        who = c.X509_get_subject_name(cert)
        for part, text in (("O", "OneClickarr"), ("CN", name)):
            need(c.X509_NAME_add_entry_by_txt(who, part.encode(), 0x1000, text.encode(), -1, -1, 0))
        if signer:
            by_cert, by_key = _load(c.PEM_read_bio_X509, signer[0]), _load(c.PEM_read_bio_PrivateKey, signer[1])
        need(c.X509_set_issuer_name(cert, c.X509_get_subject_name(by_cert or cert)))
        room = ctypes.create_string_buffer(256)  # an X509V3_CTX, which has less than 100 bytes
        c.X509V3_set_ctx(room, by_cert or cert, cert, None, None, 0)
        for kind, text, must in extras:
            one = need(c.X509V3_EXT_conf_nid(None, room, c.OBJ_sn2nid(kind.encode()), (("critical," if must else "") + text).encode()))
            need(c.X509_add_ext(cert, one, -1))
            c.X509_EXTENSION_free(one)
        need(c.X509_sign(cert, by_key or own, c.EVP_sha256()))
        return _pem(lambda bio: c.PEM_write_bio_X509(bio, cert)), _pem(lambda bio: c.PEM_write_bio_PKCS8PrivateKey(bio, own, None, None, 0, None, None))
    finally:
        for free, what in ((c.X509_free, cert), (c.X509_free, by_cert), (c.EVP_PKEY_free, own), (c.EVP_PKEY_free, by_key)):
            if what:
                free(what)


def rsa_key():
    """A key for signing answers, which apps check with its public half."""
    own = need(lib().EVP_PKEY_Q_keygen(None, None, b"RSA", ctypes.c_size_t(2048)))
    try:
        return _pem(lambda bio: lib().PEM_write_bio_PKCS8PrivateKey(bio, own, None, None, 0, None, None))
    finally:
        lib().EVP_PKEY_free(own)


def authority(name, extra=(), years=10):
    """The home key. extra: more names it may vouch for, such as the name of this computer."""
    nets = [ipaddress.ip_network(r) for r in (*RANGES, *RANGES6)]
    allowed = [f"permitted;DNS:{e}" for e in dict.fromkeys([*ENDINGS, *extra])] + [f"permitted;IP:{n.network_address}/{n.netmask}" for n in nets]
    return _make(name, years * 365, [("basicConstraints", "CA:TRUE,pathlen:0", True), ("keyUsage", "keyCertSign,cRLSign", True), ("subjectKeyIdentifier", "hash", False), ("nameConstraints", ",".join(allowed), True)])


def for_names(signer, names, days=390):
    """A certificate for this computer: names and numbers. signer: (certificate, key) of the authority."""
    said = ",".join(f"{'IP' if _number(n) else 'DNS'}:{n}" for n in names)
    return _make("This server", days, [("basicConstraints", "CA:FALSE", True), ("keyUsage", "digitalSignature", True), ("extendedKeyUsage", "serverAuth", False), ("subjectKeyIdentifier", "hash", False), ("authorityKeyIdentifier", "keyid", False), ("subjectAltName", said, False)], signer)


def _number(text):
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


def may_vouch(name, extra=()):
    """Whether the home key is allowed to vouch for this name or number."""
    at = _number(name)
    if at:
        return any(at in ipaddress.ip_network(r) for r in (*RANGES, *RANGES6) if ipaddress.ip_network(r).version == at.version)
    return bool(re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*", name)) and any(name == e or name.endswith(f".{e}") for e in (*ENDINGS, *extra))


def der(pem):
    return ssl.PEM_cert_to_DER_cert(pem.decode())


def java_store(pems):
    """Java looks for certificates in a file of its own kind (JKS). It holds only public ones, so its password is the one everybody uses."""
    entries = []
    for n, one in enumerate(re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pems, re.S)):
        name, body = f"c{n}".encode(), der(one)
        entries.append(struct.pack(">IH", 2, len(name)) + name + struct.pack(">QH", 0, 5) + b"X.509" + struct.pack(">I", len(body)) + body)
    text = struct.pack(">III", 0xFEEDFEED, 2, len(entries)) + b"".join(entries)
    return text + hashlib.sha1("changeit".encode("utf-16-be") + b"Mighty Aphrodite" + text).digest()


def facts(pem, spot):
    """{"names": [...], "until": time} of a certificate. spot: where a file may be put for a moment."""
    at = os.path.join(spot, f".look-{secrets.token_hex(4)}")
    with open(at, "wb") as f:
        f.write(pem)
    try:
        got = ssl._ssl._test_decode_cert(at)  # the only way in Python to read one that is not in use
    finally:
        os.remove(at)
    return {"names": sorted(v for _, v in got.get("subjectAltName", ())), "until": ssl.cert_time_to_seconds(got["notAfter"])}
