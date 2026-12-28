from itsdangerous import BadSignature, TimestampSigner

from fieldline.config import get_settings

COOKIE = "fieldline_session"


def signer() -> TimestampSigner:
    return TimestampSigner(get_settings().secret_key)


def issue_session(user_id: str) -> str:
    return signer().sign(user_id.encode()).decode()


def read_session(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return signer().unsign(token, max_age=60 * 60 * 12).decode()
    except BadSignature:
        return None
