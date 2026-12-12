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
    try:
        r = request("POST", f"{endpoint}/api/v1/sendTemplateMessage", params={"whatsappNumber": num},
                    json_body={"template_name": template, "broadcast_name": broadcast,
                               "parameters": [{"name": str(k), "value": clean(v)} for k, v in params.items()]},
                    headers={"Authorization": tok})
        return {"sent": bool(r.get("result", True)), "response": r.get("info") or ""}
    except ApiError as e:
        return {"sent": False, "reason": e.message}
