"""Where a reset code leaves the building.

Gmail over its HTTP API is the transport, because the free host blocks outbound
SMTP on 25, 465 and 587. The credential is a refresh token in the database: the
host cannot write its own environment, and its filesystem is wiped on every
deploy, so the database is the only durable place only the app can read.

Nothing is wired until the owner consents. can_send() is False until a
credential row exists, and every caller must treat that as "cannot send" and say
so, never as "sent".
"""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

TOKEN_URL = "https://oauth2.googleapis.com/token"
CONSENT_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_SEND = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GMAIL_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
DEFAULT_REDIRECT = "https://greenify-api-50cz.onrender.com/api/auth/google/callback"


class MailNotConfigured(RuntimeError):
    """No transport, no credential, or the exchange failed: nothing was sent."""


def transport_name() -> str:
    return (os.getenv("MAIL_TRANSPORT") or "none").strip().lower()


def client_id() -> str:
    return (os.getenv("GMAIL_CLIENT_ID") or "").strip()


def client_secret() -> str:
    return (os.getenv("GMAIL_CLIENT_SECRET") or "").strip()


def redirect_uri() -> str:
    return (os.getenv("GMAIL_REDIRECT_URI") or DEFAULT_REDIRECT).strip()


def authorization_url(state: str) -> str:
    """The consent link the owner opens once.

    Offline access and an explicit consent prompt are what make Google return a
    refresh token; without them a second handshake returns nothing to store. The
    hint only preselects the shop's own address, it grants nothing.
    """
    params = {
        "client_id": client_id(),
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": GMAIL_SEND_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    hint = (os.getenv("MAIL_FROM") or "").strip()
    if "@" in hint:
        params["login_hint"] = hint
    return CONSENT_URL + "?" + urllib.parse.urlencode(params)


def setup_enabled() -> bool:
    """The callback route is inert unless this is explicitly on."""
    return (os.getenv("MAIL_SETUP_ENABLED") or "").strip().lower() in {"1", "true", "yes"}


def credential(db):
    from app.models.mail import MailCredential

    return db.query(MailCredential).order_by(MailCredential.id.desc()).first()


def can_send(db) -> bool:
    if transport_name() != "gmail_api":
        return False
    if not client_id() or not client_secret():
        return False
    return credential(db) is not None


def _post_form(url: str, data: dict, timeout: int = 20) -> dict:
    body = urllib.parse.urlencode(data).encode()
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:200]
        raise MailNotConfigured(f"mail provider refused: {error.code} {detail}") from error
    except Exception as error:  # noqa: BLE001 - network, DNS, timeout
        raise MailNotConfigured(f"mail provider unreachable: {error}") from error


def exchange_code(code: str) -> tuple:
    """Trade an authorization code for a refresh token and the mailbox address."""
    payload = _post_form(
        TOKEN_URL,
        {
            "code": code,
            "client_id": client_id(),
            "client_secret": client_secret(),
            "redirect_uri": redirect_uri(),
            "grant_type": "authorization_code",
        },
    )
    refresh = payload.get("refresh_token")
    if not refresh:
        raise MailNotConfigured("no refresh token in the exchange")
    sender = ""
    access = payload.get("access_token")
    if access:
        request = urllib.request.Request(
            GMAIL_PROFILE, headers={"Authorization": f"Bearer {access}"}
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                sender = (json.loads(response.read() or b"{}").get("emailAddress") or "").strip()
        except Exception:  # noqa: BLE001 - the address is nice to have, not required
            sender = ""
    return refresh, sender


def _access_token(refresh_token: str) -> str:
    payload = _post_form(
        TOKEN_URL,
        {
            "refresh_token": refresh_token,
            "client_id": client_id(),
            "client_secret": client_secret(),
            "grant_type": "refresh_token",
        },
    )
    token = payload.get("access_token")
    if not token:
        raise MailNotConfigured("no access token in the refresh")
    return token


def _note(db, action_detail: str, sender: str, summary: str) -> None:
    """One activity row. The subject is the address, never the token."""
    from app.services import activity_service

    try:
        activity_service.record(
            db, None, "update", "mail", None,
            subject=sender, detail=action_detail, summary=summary,
        )
    except Exception:  # noqa: BLE001 - the log must never break a send
        db.rollback()


def mark_down(db, reason: str) -> None:
    sender = ""
    try:
        row = credential(db)
        sender = row.sender if row else ""
    except Exception:  # noqa: BLE001
        sender = ""
    _note(db, "down", sender, f"Reset mail is down{(': ' + reason) if reason else ''}")


def send_reset_link(db, to: str, code: str, link: str) -> None:
    """Send the reset link, with the six digits underneath for anyone who would
    rather type them. The link carries the opaque token, never the code."""
    if not can_send(db):
        raise MailNotConfigured("no mail transport is configured")
    row = credential(db)
    try:
        access = _access_token(row.refresh_token)
    except MailNotConfigured as error:
        mark_down(db, "the refresh token was refused")
        raise MailNotConfigured(str(error)) from error

    message = EmailMessage()
    message["To"] = to
    message["From"] = row.sender or "greenify.eg@gmail.com"
    message["Subject"] = "Greenify password reset"
    message.set_content(
        "Open this link to choose a new password. It works once, for 30 minutes:\n"
        "{link}\n\n"
        "If you would rather type a code, this one works once, for 10 minutes: {code}\n\n"
        "If you did not ask for this, ignore this message and nothing changes.\n\n"
        "افتح اللينك ده عشان تختار كلمة سر جديدة. شغّال مرة واحدة، ولمدة 30 دقيقة:\n"
        "{link}\n\n"
        "ولو تحب تكتب كود، ده كود شغّال مرة واحدة ولمدة 10 دقايق: {code}\n\n"
        "لو مطلبتهوش، اتجاهله ومش هيحصل أي حاجة.\n".format(link=link, code=code)
    )
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    request = urllib.request.Request(
        GMAIL_SEND,
        data=json.dumps({"raw": raw}).encode(),
        headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as error:
        mark_down(db, f"the send was refused ({error.code})")
        raise MailNotConfigured(f"send refused: {error.code}") from error
    except Exception as error:  # noqa: BLE001
        mark_down(db, f"the send failed ({type(error).__name__})")
        raise MailNotConfigured("send failed") from error


def send_reset_code(db, to: str, code: str) -> None:
    """Send the six digits, or raise MailNotConfigured without pretending."""
    if not can_send(db):
        raise MailNotConfigured("no mail transport is configured")
    row = credential(db)
    try:
        access = _access_token(row.refresh_token)
    except MailNotConfigured as error:
        mark_down(db, "the refresh token was refused")
        raise MailNotConfigured(str(error)) from error

    message = EmailMessage()
    message["To"] = to
    message["From"] = row.sender or "greenify.eg@gmail.com"
    message["Subject"] = "Greenify password reset code"
    message.set_content(
        "Your Greenify reset code is {code}. It works once, for 10 minutes.\n"
        "If you did not ask for it, ignore this message and nothing changes.\n\n"
        "كود استعادة كلمة السر في Greenify هو {code}. صالح مرة واحدة ولمدة 10 دقايق.\n"
        "لو مطلبتهوش، اتجاهله ومش هيحصل أي حاجة.\n".format(code=code)
    )
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    request = urllib.request.Request(
        GMAIL_SEND,
        data=json.dumps({"raw": raw}).encode(),
        headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as error:
        mark_down(db, f"the send was refused ({error.code})")
        raise MailNotConfigured(f"send refused: {error.code}") from error
    except Exception as error:  # noqa: BLE001
        mark_down(db, "the send failed")
        raise MailNotConfigured(f"send failed: {error}") from error
