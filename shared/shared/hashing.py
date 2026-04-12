import hashlib
import re
import unicodedata


def sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def normalize_url(url: str) -> str:
    return url.strip().rstrip("/").split("#")[0].lower()


def url_hash(url: str) -> str:
    return sha256_hex(normalize_url(url))


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text.lower()).strip()


def text_hash(text: str) -> str:
    return sha256_hex(normalize_text(text))


def content_checksum(content: bytes) -> str:
    return hashlib.md5(content, usedforsecurity=False).hexdigest()


def simple_simhash(text: str, bits: int = 64) -> int:
    v = [0] * bits
    for token in normalize_text(text).split():
        h = int(hashlib.md5(token.encode(), usedforsecurity=False).hexdigest(), 16)
        for i in range(bits):
            v[i] += 1 if (h & (1 << i)) else -1
    fp = sum((1 << i) for i in range(bits) if v[i] > 0)
    return fp - (1 << 64) if fp >= (1 << 63) else fp
