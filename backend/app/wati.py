"""WhatsApp messages through Wati. Business-initiated WhatsApp messages need a
Meta-approved template, so each message type has a template name in Settings.
If Wati or the template isn't set, the message is skipped and the app shows a
copy-and-forward version instead."""
from . import secretstore
from .http import ApiError, request


def configured():
    return secretstore.configured("wati", "endpoint", "token")


def clean(value):
    """WhatsApp rejects template values with newlines, tabs or long runs of spaces."""
    text = " ".join(str(value if value not in (None, "") else "-").split())
    return text[:1000]


def send_template(number, template, params, broadcast="aadya-backoffice"):
    if not number or not template or not configured():
        return {"sent": False, "reason": "not configured"}
    endpoint = secretstore.get("wati", "endpoint").rstrip("/")
    tok = secretstore.get("wati", "token")
    if not tok.lower().startswith("bearer "):
        tok = "Bearer " + tok
    num = "".join(ch for ch in number if ch.isdigit())
    if len(num) == 10:
        num = "91" + num
    if tok[7:].strip().startswith("wati_"):
        return _send_v3(endpoint, tok, num, template, params, broadcast)
    try:
        r = request("POST", f"{endpoint}/api/v1/sendTemplateMessage", params={"whatsappNumber": num},
                    json_body={"template_name": template, "broadcast_name": broadcast,
                               "parameters": [{"name": str(k), "value": clean(v)} for k, v in params.items()]},
                    headers={"Authorization": tok})
        return {"sent": bool(r.get("result", True)), "response": r.get("info") or ""}
    except ApiError as e:
        return {"sent": False, "reason": e.message}


def _send_v3(endpoint, tok, num, template, params, broadcast):
    """New-style Wati keys (wati_...) use the v3 API, which has no account number in the path."""
    base = "/".join(endpoint.split("/")[:3])
    try:
        r = request("POST", f"{base}/api/ext/v3/messageTemplates/send",
                    json_body={"template_name": template, "broadcast_name": broadcast,
                               "recipients": [{"phone_number": num,
                                               "custom_params": [{"name": str(k), "value": clean(v)}
                                                                 for k, v in params.items()]}]},
                    headers={"Authorization": tok})
    except ApiError as e:
        return {"sent": False, "reason": e.message, "detail": str(getattr(e, "payload", ""))[:300]}
    errs = [e for rec in (r.get("recipients") or []) for e in (rec.get("errors") or [])]
    ok = bool(r.get("success", True)) and not errs
    return {"sent": ok, "response": "" if ok else str(errs or r)[:300]}
