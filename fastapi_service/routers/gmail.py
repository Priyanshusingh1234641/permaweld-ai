"""
Gmail integration — read/categorize/reply/send, wrapping agents/gmail_agent.py.

IMPORTANT — one-time manual setup required before this works:
The existing C:\\Users\\rajpu\\Desktop\\permaweld_ai\\credentials.json is a "Desktop app" OAuth client
(redirect_uris=['http://localhost'], no path), which only supports the
run_local_server flow (opens a browser + binds a local port on the SAME
machine running the script) — that doesn't work from a web backend.

To connect Gmail from this web app, create a NEW OAuth client in Google Cloud
Console: APIs & Services -> Credentials -> Create Credentials -> OAuth client ID
-> Application type "Web application" -> Authorized redirect URI:
    http://127.0.0.1:8000/gmail/oauth/callback
Download the JSON and save it as C:\\Users\\rajpu\\Desktop\\permaweld_ai\\web_credentials.json.
Until that file exists, /gmail/connect/{role} returns a clear "not configured"
error instead of crashing.
"""
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()

WEB_CREDS_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\web_credentials.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
REDIRECT_URI = "http://127.0.0.1:8000/gmail/oauth/callback"
WEB_APP_GMAIL_URL = "http://localhost:5173/gmail"

VALID_ROLES = {"md", "desk1", "desk2", "desk3"}


def _token_file(role: str) -> str:
    return rf"C:\Users\rajpu\Desktop\permaweld_ai\tokens\token_{role}.json"


@router.get("/status/{role}")
def status(role: str):
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    from agents.gmail_agent import is_authenticated
    return {
        "connected": is_authenticated(role),
        "web_oauth_configured": os.path.exists(WEB_CREDS_FILE),
    }


@router.get("/connect/{role}")
def connect(role: str):
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    if not os.path.exists(WEB_CREDS_FILE):
        raise HTTPException(
            status_code=400,
            detail="Gmail web OAuth isn't configured yet — see gmail.py docstring for the one-time Google Cloud Console setup.",
        )
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(WEB_CREDS_FILE, scopes=SCOPES, redirect_uri=REDIRECT_URI)
    auth_url, _ = flow.authorization_url(access_type="offline", prompt="consent", state=role)
    return RedirectResponse(auth_url)


@router.get("/oauth/callback")
def oauth_callback(code: str, state: str):
    role = state
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(WEB_CREDS_FILE, scopes=SCOPES, redirect_uri=REDIRECT_URI)
    flow.fetch_token(code=code)

    os.makedirs(os.path.dirname(_token_file(role)), exist_ok=True)
    with open(_token_file(role), "w", encoding="utf-8") as f:
        f.write(flow.credentials.to_json())

    return RedirectResponse(f"{WEB_APP_GMAIL_URL}?connected={role}")


def _account(role: str):
    from agents.gmail_agent import is_authenticated, GmailAccount

    if not is_authenticated(role):
        raise HTTPException(status_code=401, detail=f"Gmail not connected for {role} — connect it first")
    return GmailAccount(role)


@router.get("/stats/{role}")
def stats(role: str):
    return _account(role).get_stats()


@router.get("/emails/{role}")
def emails(role: str, max_results: int = 10, unread_only: bool = True):
    return {"emails": _account(role).get_emails(max_results, unread_only)}


@router.get("/search/{role}")
def search(role: str, query: str, max_results: int = 10):
    return {"emails": _account(role).search_emails(query, max_results)}


class CategorizeRequest(BaseModel):
    subject: str
    body: str


@router.post("/categorize/{role}")
def categorize(role: str, body: CategorizeRequest):
    return _account(role).categorize_email(body.subject, body.body)


class ReplyRequest(BaseModel):
    email: dict
    tone: str = "professional"
    extra_context: str = ""


@router.post("/generate-reply/{role}")
def generate_reply(role: str, body: ReplyRequest):
    return {"reply": _account(role).generate_reply(body.email, body.tone, body.extra_context)}


def _check_automation_allowed() -> None:
    """Phase 63 — the legacy Gmail send path previously had NO Kill Switch
    check at all, meaning an active Kill Switch (which is supposed to block
    every automated external-message path, per
    agent_core/actions/safe_action_registry.py's FORBIDDEN_ACTION_TYPES
    including EXTERNAL_MESSAGES) silently did not cover it. Checked at both
    prepare-send (fail fast, before the user even sees "ready to send") and
    at the actual send (defense in depth against the switch being flipped
    on in between)."""
    from agent_core.operations.kill_switch import get_kill_switch

    if get_kill_switch().is_active:
        raise HTTPException(status_code=503, detail="Automation Kill Switch is active — sending email is blocked until an authorized user deactivates it.")


class PrepareSendRequest(BaseModel):
    to_email: str
    subject: str
    body: str
    email_id: str | None = None
    thread_id: str | None = None


@router.post("/prepare-send/{role}")
def prepare_send(role: str, body: PrepareSendRequest):
    """Phase 63 — the explicit 'show the final draft and require
    confirmation for that specific message' step. Issues a short-lived
    token bound to this EXACT (to/subject/body/thread) payload; send-reply
    and send below only succeed if the caller later submits the identical
    payload together with this token — editing the text after this call
    invalidates the token, forcing a fresh prepare-send (i.e. a fresh
    'here is what will actually be sent' confirmation) before anything can
    go out. Never sends anything itself."""
    _check_automation_allowed()
    from agent_core.communication.send_confirmation import get_send_confirmation_store

    payload = body.model_dump()
    token = get_send_confirmation_store().issue(role, payload)
    return {"send_token": token, "expires_in_seconds": 600}


class SendReplyRequest(BaseModel):
    email_id: str
    thread_id: str
    to_email: str
    subject: str
    body: str
    send_token: str


@router.post("/send-reply/{role}")
def send_reply(role: str, body: SendReplyRequest):
    _check_automation_allowed()
    from agent_core.communication.send_confirmation import get_send_confirmation_store

    payload = {"to_email": body.to_email, "subject": body.subject, "body": body.body, "email_id": body.email_id, "thread_id": body.thread_id}
    if not get_send_confirmation_store().consume(body.send_token, role, payload):
        raise HTTPException(status_code=409, detail="This draft was not confirmed, has already been sent, or was edited after confirming — call prepare-send again with the final text.")

    ok = _account(role).send_reply(body.email_id, body.thread_id, body.to_email, body.subject, body.body)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to send reply")
    return {"status": "ok"}


class SendEmailRequest(BaseModel):
    to_email: str
    subject: str
    body: str
    send_token: str


@router.post("/send/{role}")
def send_new_email(role: str, body: SendEmailRequest):
    _check_automation_allowed()
    from agent_core.communication.send_confirmation import get_send_confirmation_store

    # email_id/thread_id included (as None) so this payload shape matches
    # PrepareSendRequest.model_dump() byte-for-byte for a new (non-reply)
    # email, where the caller simply omits those two fields.
    payload = {"to_email": body.to_email, "subject": body.subject, "body": body.body, "email_id": None, "thread_id": None}
    if not get_send_confirmation_store().consume(body.send_token, role, payload):
        raise HTTPException(status_code=409, detail="This draft was not confirmed, has already been sent, or was edited after confirming — call prepare-send again with the final text.")

    ok = _account(role).send_new_email(body.to_email, body.subject, body.body)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to send email")
    return {"status": "ok"}


@router.post("/mark-read/{role}/{email_id}")
def mark_read(role: str, email_id: str):
    ok = _account(role).mark_as_read(email_id)
    return {"status": "ok" if ok else "failed"}
