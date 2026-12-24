import hashlib
import hmac
import time

MAX_AGE_SECONDS = 300


def sign(secret: str, timestamp: str, body: bytes) -> str:
    signed_content = timestamp.encode() + b"." + body
    return "sha256=" + hmac.new(secret.encode(), signed_content, hashlib.sha256).hexdigest()


def is_valid_signature(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    """True if the sender knows the secret and signed this exact body in the last minutes.
    The time limit stops someone from sending a copied request again later."""
    if not timestamp.isdecimal() or abs(time.time() - int(timestamp)) > MAX_AGE_SECONDS:
        return False
    # compare_digest takes the same time for any wrong value, so timing reveals nothing.
    return hmac.compare_digest(sign(secret, timestamp, body).encode(), signature.encode())
