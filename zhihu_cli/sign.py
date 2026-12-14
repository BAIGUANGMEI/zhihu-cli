"""Zhihu web API request signing (x-zse-96, v2).

Some Zhihu endpoints (e.g. ``/api/v4/questions/{id}`` and
``/api/v4/topics/{id}``) reject unsigned requests with::

    {"error": {"message": "请求参数异常，请升级客户端后重试。", "code": 10003}}

The web client signs such requests with ``x-zse-93: 101_3_3.0`` and
``x-zse-96: 2.0_<signature>``.  The signature is derived from the request
path, the ``d_c0`` cookie and (for write requests) the request body:

1. ``md5(zse93 + "+" + path + "+" + d_c0 [+ "+" + body])`` (hex digest)
2. encrypt the hex digest with Zhihu's custom block cipher
3. prefix the result with ``2.0_``

The cipher is a port of Zhihu's client-side implementation
(originally from the zhihu-plus-plus / zhihu-mcp-server projects).
"""

from __future__ import annotations

import hashlib
import urllib.parse

ZSE93 = "101_3_3.0"

_ZK = [
    1170614578, 1024848638, 1413669199, 3951632832, 3528873006, 2921909214,
    4151847688, 3997739139, 1933479194, 3323781115, 3888513386, 460404854,
    3747539722, 2403641034, 2615871395, 2119585428, 2265697227, 2035090028,
    2773447226, 4289380121, 4217216195, 2200601443, 3051914490, 1579901135,
    1321810770, 456816404, 2903323407, 4065664991, 330002838, 3506006750,
    363569021, 2347096187,
]

_ZB = bytes([
    20, 223, 245, 7, 248, 2, 194, 209, 87, 6, 227, 253, 240, 128, 222, 91,
    237, 9, 125, 157, 230, 93, 252, 205, 90, 79, 144, 199, 159, 197, 186,
    167, 39, 37, 156, 198, 38, 42, 43, 168, 217, 153, 15, 103, 80, 189, 71,
    191, 97, 84, 247, 95, 36, 69, 14, 35, 12, 171, 28, 114, 178, 148, 86,
    182, 32, 83, 158, 109, 22, 255, 94, 238, 151, 85, 77, 124, 254, 18, 4,
    26, 123, 176, 232, 193, 131, 172, 143, 142, 150, 30, 10, 146, 162, 62,
    224, 218, 196, 229, 1, 192, 213, 27, 110, 56, 231, 180, 138, 107, 242,
    187, 54, 120, 19, 44, 117, 228, 215, 203, 53, 239, 251, 127, 81, 11,
    133, 96, 204, 132, 41, 115, 73, 55, 249, 147, 102, 48, 122, 145, 106,
    118, 74, 190, 29, 16, 174, 5, 177, 129, 63, 113, 99, 31, 161, 76, 246,
    34, 211, 13, 60, 68, 207, 160, 65, 111, 82, 165, 67, 169, 225, 57, 112,
    244, 155, 51, 236, 200, 233, 58, 61, 47, 100, 137, 185, 64, 17, 70, 234,
    163, 219, 108, 170, 166, 59, 149, 52, 105, 24, 212, 78, 173, 45, 0, 116,
    226, 119, 136, 206, 135, 175, 195, 25, 92, 121, 208, 126, 139, 3, 75,
    141, 21, 130, 98, 241, 40, 154, 66, 184, 49, 181, 46, 243, 88, 101,
    183, 8, 23, 72, 188, 104, 179, 210, 134, 250, 201, 164, 89, 216, 202,
    220, 50, 221, 152, 140, 33, 235, 214,
])

_ALPHABET = "6fpLRqJO8M/c3jnYxFkUVC4ZIG12SiH=5v0mXDazWBTsuw7QetbKdoPyAl+hN9rgE"
_KEY16 = b"059053f7d15e01d7"
_MASK = 0xFFFFFFFF


def _rotl(n: int, bits: int) -> int:
    return ((n << bits) | (n >> (32 - bits))) & _MASK


def _g_transform(tt: int) -> int:
    te0 = (tt >> 24) & 0xFF
    te1 = (tt >> 16) & 0xFF
    te2 = (tt >> 8) & 0xFF
    te3 = tt & 0xFF
    ti = (
        (_ZB[te0] << 24)
        | (_ZB[te1] << 16)
        | (_ZB[te2] << 8)
        | _ZB[te3]
    )
    return (
        ti ^ _rotl(ti, 2) ^ _rotl(ti, 10) ^ _rotl(ti, 18) ^ _rotl(ti, 24)
    ) & _MASK


def _r_block(input16: bytes) -> bytes:
    tr = [0] * 36
    for k in range(4):
        tr[k] = int.from_bytes(input16[4 * k:4 * k + 4], "big")
    for i in range(32):
        ta = _g_transform(
            (tr[i + 1] ^ tr[i + 2] ^ tr[i + 3] ^ _ZK[i]) & _MASK
        )
        tr[i + 4] = (tr[i] ^ ta) & _MASK
    return b"".join(tr[j].to_bytes(4, "big") for j in (35, 34, 33, 32))


def _x_blocks(data: bytes, iv: bytes) -> bytes:
    out = bytearray()
    for off in range(0, len(data), 16):
        block = data[off:off + 16]
        mixed = bytes(a ^ b for a, b in zip(block, iv, strict=True))
        iv = _r_block(mixed)
        out += iv
    return bytes(out)


def _custom_encode(data: bytes) -> str:
    data = bytes(data)
    rem = len(data) % 3
    if rem:
        data += b"\x00" * (3 - rem)

    out = []
    i = 0
    p = len(data) - 1
    while p >= 0:
        v = 0
        for k in range(3):
            mask = (58 >> (8 * (i % 4))) & 0xFF
            v |= ((data[p - k] ^ mask) & 0xFF) << (8 * k)
            i += 1
        out.append(_ALPHABET[v & 63])
        out.append(_ALPHABET[(v >> 6) & 63])
        out.append(_ALPHABET[(v >> 12) & 63])
        out.append(_ALPHABET[(v >> 18) & 63])
        p -= 3
    return "".join(out)


def _encrypt_v4(text: str) -> str:
    encoded = urllib.parse.quote(text, safe="-_.!~*'()")
    plain = [210, 0] + list(encoded.encode())
    pad = 16 - (len(plain) % 16)
    plain += [pad] * pad

    first = bytes((plain[i] ^ _KEY16[i] ^ 42) & 0xFF for i in range(16))
    c0 = _r_block(first)
    rest = bytes(plain[16:])
    cipher = c0 + (_x_blocks(rest, c0) if rest else b"")
    return _custom_encode(cipher)


def sign_url(url: str, d_c0: str, body: str | None = None) -> str:
    """Return the ``x-zse-96`` header value for ``url``.

    Args:
        url: Full request URL or path, including query string if any.
        d_c0: The ``d_c0`` cookie value from the logged-in session.
        body: Raw request body for write requests, ``None`` for GET.

    Returns:
        A header value such as ``2.0_xxxx``.
    """
    parsed = urllib.parse.urlsplit(url)
    path = parsed.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    if parsed.query:
        path = f"{path}?{parsed.query}"
    parts = [ZSE93, path, d_c0]
    if body is not None:
        parts.append(body)
    digest = hashlib.md5("+".join(parts).encode()).hexdigest()
    return "2.0_" + _encrypt_v4(digest)
