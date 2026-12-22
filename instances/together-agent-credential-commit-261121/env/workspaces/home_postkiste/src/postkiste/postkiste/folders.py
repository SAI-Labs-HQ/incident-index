"""IMAP folder names use modified UTF-7 (RFC 3501, 5.1.3)."""
import base64


def decode(name: str) -> str:
    """Decode a raw folder name, e.g. 'Entw&APw-rfe' -> 'Entwürfe'."""
    out, rest = [], name
    while rest:
        plain, amp, rest = rest.partition("&")
        out.append(plain)
        if not amp:
            break
        chunk, _, rest = rest.partition("-")
        if not chunk:
            out.append("&")
            continue
        # modified base64 uses ',' where base64 has '/', and leaves out the padding
        raw = base64.b64decode(chunk.replace(",", "/") + "=" * (-len(chunk) % 4))
        out.extend(chr(int.from_bytes(raw[i:i + 2], "big")) for i in range(0, len(raw), 2))
    return "".join(out)
