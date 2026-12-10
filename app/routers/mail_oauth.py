"""The one route that can mint a mail credential, and it is inert by default.

It exists for a single handshake: the owner grants Gmail access in a browser, the
code comes back here, the exchange happens server-side, and the refresh token
lands in a database row that nothing returns over HTTP. Unless MAIL_SETUP_ENABLED
is on and a live single-use state row exists, the route answers 404.
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_admin
from app.database import get_db
from app.models.mail import MailCredential, MailSetup
from app.models.user import User
from app.services import activity_service, mail_service

router = APIRouter(prefix="/api/auth", tags=["Mail setup"])

logger = logging.getLogger("greenify.mail_oauth")

SETUP_STATE_MINUTES = 15

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Greenify mail</title><style>
body{{font-family:system-ui,-apple-system,sans-serif;margin:0;display:grid;
place-items:center;min-height:100vh;background:#f5efe4;color:#1d2a22}}
main{{max-width:34rem;padding:2rem;border:1px solid #cfc3a6;border-radius:6px;background:#fdfaf3}}
h1{{font-size:1.25rem;margin:0 0 .5rem}}p{{margin:.25rem 0;line-height:1.5}}
</style></head><body><main><h1>{title}</h1><p>{body}</p></main></body></html>"""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _page(title: str, body: str, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(PAGE.format(title=title, body=body), status_code=status_code)


def create_setup(db: Session) -> str:
    """Make one pending handshake. The state is the only thing that leaves the host."""
    state = secrets.token_urlsafe(32)
    db.add(MailSetup(state=state, expires_at=_now() + timedelta(minutes=SETUP_STATE_MINUTES)))
    db.commit()
    return state


@router.post("/google/start")
def google_start(
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Hand the owner one consent link, and nothing else.

    Admin-only, and inert unless MAIL_SETUP_ENABLED is on, so the link cannot be
    minted by anyone who happens to find the route. What comes back is a public
    client id and a single-use state; the token never travels this way.
    """
    if not mail_service.setup_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    if not mail_service.client_id() or not mail_service.client_secret():
        raise HTTPException(status_code=503, detail="The Gmail client is not configured")
    if mail_service.credential(db) is not None:
        raise HTTPException(status_code=409, detail="A mailbox is already connected")
    state = create_setup(db)
    return {"url": mail_service.authorization_url(state), "expires_in_minutes": SETUP_STATE_MINUTES}


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    db: Session = Depends(get_db),
):
    """Anything that goes wrong here ends on the sign-in screen with a reason.

    A handshake that arrives with the wrong parameters, or that fails halfway,
    used to raise and answer 500 to a browser that was following a link. The
    customer gets a page back instead, and the shop's own sign-in screen says
    the connection did not complete.
    """
    try:
        return _google_callback(request, code=code, state=state, error=error, db=db)
    except HTTPException:
        raise
    except Exception:
        logger.exception("google callback failed")
        return _back_to_sign_in(request, "google_error")


def _back_to_sign_in(request: Request, reason: str) -> RedirectResponse:
    base = (settings.frontend_url or "").rstrip("/") or str(request.base_url).rstrip("/")
    return RedirectResponse(f"{base}/login?error={reason}", status_code=303)


def _google_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = None):
    if not mail_service.setup_enabled():
        raise HTTPException(status_code=404, detail="Not Found")

    if error:
        return _page("Not connected", "Google reported that permission was not granted. Nothing changed.", 400)

    if mail_service.credential(db) is not None:
        return _page("Already connected", "A mailbox is already connected, so nothing changed.", 410)

    # Claim the state in the same statement that reads it: a replay finds nothing.
    claimed = (
        db.query(MailSetup)
        .filter(
            MailSetup.state == state,
            MailSetup.used_at.is_(None),
            MailSetup.expires_at > _now(),
        )
        .update({MailSetup.used_at: _now()}, synchronize_session=False)
    )
    db.commit()
    if claimed != 1:
        return _page("Link expired", "This setup link is no longer valid. Ask for a new one.", 410)

    if not code:
        return _page("No code", "Google did not return a code, so nothing changed.", 400)

    try:
        refresh_token, sender = mail_service.exchange_code(code)
    except mail_service.MailNotConfigured:
        return _page("Not connected", "The code could not be exchanged, so nothing changed.", 400)

    db.add(MailCredential(sender=sender, refresh_token=refresh_token))
    activity_service.record(
        db,
        None,
        "update",
        "mail",
        None,
        subject=sender,
        detail="connected",
        summary=f"Reset mail connected as {sender or 'an unnamed mailbox'}",
        commit=False,
    )
    db.commit()

    # The page says who is connected and nothing else: no code, no token.
    return _page(
        "Connected",
        f"Greenify will send password reset codes from {sender or 'the connected mailbox'}.",
    )
