"""A notice for the person in front of the browser.

Nodes that have no status field (Ayaori Universal Loader) do not stop on a
suspicious but workable input; they tell the person.
The browser side (`web/js/shared/notice.js`) shows the event as a ComfyUI toast.
Sending never raises: a notice that cannot be delivered must not break a run.
"""

NOTICE_EVENT = "ayaori.notice"


def send_notice(summary, detail, severity="warn"):
    try:
        from server import PromptServer
        PromptServer.instance.send_sync(NOTICE_EVENT, {"severity": severity, "summary": summary, "detail": detail})
    except Exception:  # noqa: BLE001 - outside ComfyUI, or no browser connected
        pass
