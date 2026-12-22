# SPDX-License-Identifier: Apache-2.0
"""Notify the owner by email, by Windows toast, or both.

Usage:
  python notify.py "subject" ["body"] [--email] [--toast]
  some-command | python notify.py "subject" -      (body read from stdin)

With neither --email nor --toast, both channels are used. Exit status is 0 when every
requested channel succeeded and 1 otherwise; each channel's outcome is printed to stderr.

Importable too: `from notify import notify; notify("subject", "body")`.

Email goes through Gmail's SMTP server (smtp.gmail.com:587, STARTTLS) and is configured
entirely from the environment, so no address or secret lives in the repo:
  DROME_NOTIFY_FROM          the sending Gmail address
  DROME_NOTIFY_TO            the recipient; several may be given, comma-separated
  DROME_GMAIL_APP_PASSWORD   a Gmail App Password for the sender, never the account password

The toast uses Windows' own notification API through PowerShell and needs nothing installed.
It only reaches someone sitting at this machine.
"""
import argparse
import os
import smtplib
import subprocess
import sys
from email.message import EmailMessage
from xml.sax.saxutils import escape

SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 587

# Toasts must be attributed to a registered app; this is PowerShell's AppUserModelID.
_TOAST_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
# The toast XML reaches PowerShell through an environment variable, so no quoting of
# subject or body is needed on the command line.
_TOAST_PS = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
    "ContentType = WindowsRuntime] | Out-Null; "
    "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType = WindowsRuntime] "
    "| Out-Null; "
    "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:DROME_TOAST_XML); "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "$env:DROME_TOAST_APP).Show([Windows.UI.Notifications.ToastNotification]::new($x))"
)


def send_email(subject: str, body: str) -> None:
    """Send one message; raises on missing configuration or SMTP failure."""
    missing = [v for v in ("DROME_NOTIFY_FROM", "DROME_NOTIFY_TO", "DROME_GMAIL_APP_PASSWORD")
               if not os.environ.get(v)]
    if missing:
        raise RuntimeError("not configured: " + ", ".join(missing))
    sender = os.environ["DROME_NOTIFY_FROM"]
    to = [a.strip() for a in os.environ["DROME_NOTIFY_TO"].split(",") if a.strip()]
    msg = EmailMessage()
    msg["From"] = f"drome <{sender}>"
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(body or subject)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as s:
        s.starttls()
        s.login(sender, os.environ["DROME_GMAIL_APP_PASSWORD"])
        s.send_message(msg)


def show_toast(subject: str, body: str) -> None:
    """Show a Windows toast; raises when not on Windows or PowerShell fails."""
    if sys.platform != "win32":
        raise RuntimeError("toasts need Windows")
    lines = [subject] + ([body[:500]] if body else [])  # toasts truncate long text anyway
    texts = "".join(f"<text>{escape(t)}</text>" for t in lines)
    xml = f'<toast><visual><binding template="ToastGeneric">{texts}</binding></visual></toast>'
    env = dict(os.environ, DROME_TOAST_XML=xml, DROME_TOAST_APP=_TOAST_APP_ID)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_PS],
                       env=env, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or f"powershell exited {r.returncode}")


CHANNELS = {"email": send_email, "toast": show_toast}


def notify(subject: str, body: str = "", channels=("email", "toast")) -> dict:
    """Try each channel independently; return {channel: None on success, or the error}."""
    results = {}
    for name in channels:
        try:
            CHANNELS[name](subject, body)
            results[name] = None
        except Exception as e:  # one failing channel must not stop the others
            results[name] = e
    return results


def main() -> int:
    p = argparse.ArgumentParser(description="Notify the owner by email and/or Windows toast.")
    p.add_argument("subject")
    p.add_argument("body", nargs="?", default="", help='message body; "-" reads stdin')
    p.add_argument("--email", action="store_true", help="send email")
    p.add_argument("--toast", action="store_true", help="show a Windows toast")
    a = p.parse_args()
    body = sys.stdin.read() if a.body == "-" else a.body
    channels = [c for c in CHANNELS if getattr(a, c)] or list(CHANNELS)
    results = notify(a.subject, body, channels)
    for name, err in results.items():
        print(f"{name}: {'ok' if err is None else f'FAILED ({err})'}", file=sys.stderr)
    return 0 if all(e is None for e in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
