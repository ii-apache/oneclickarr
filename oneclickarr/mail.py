"""Outgoing e-mail: typed in once, and handed to every app that can send some."""
import email.message
import email.utils
import smtplib
import socket
import ssl

from .drives import No

WAYS = ("ssl", "starttls", "none")


def check(ask):
    """The answers of the person, tidied. Raises No when something can't be right."""
    out = {k: str(ask.get(k) or "").strip() for k in ("address", "host", "user", "security")}
    out["password"] = str(ask.get("password") or "")
    if out["host"].endswith(("gmail.com", "mail.me.com", "yahoo.com")):
        out["password"] = out["password"].replace(" ", "")  # they show app passwords with spaces in them
    if out["address"].count("@") != 1 or any(c in out["address"] for c in ' ,;<>"\r\n'):
        raise No("This e-mail address does not look right.")
    if not out["host"] or any(c in out["host"] for c in " /:@"):
        raise No("Type the name of the mail server, for example smtp.example.com.")
    if out["security"] not in WAYS:
        raise No("Pick a kind of security.")
    try:
        out["port"] = int(ask.get("port"))
        if not 0 < out["port"] < 65536:
            raise ValueError
    except (TypeError, ValueError):
        raise No("The port is a number, usually 465 or 587.") from None
    if any(c in v for v in (out["user"], out["password"]) for c in "\r\n"):
        raise No("The name and password can't have more than one line.")
    out["user"] = out["user"] or out["address"]
    return out


def test(box, name):
    send(box, name, "Your apps can send e-mail now", "OneClickarr sent this to try the mail settings. It works, so there is nothing to do.\n\nEvery app that can send e-mail uses these settings from now on.\n")


def send(box, name, subject, text):
    """Signs in and sends a message to the person's own address."""
    note = email.message.EmailMessage()
    note["Subject"], note["From"], note["To"] = subject, email.utils.formataddr((name, box["address"])), box["address"]
    note["Date"], note["Message-ID"] = email.utils.formatdate(), email.utils.make_msgid(domain=box["address"].split("@")[1])
    note.set_content(text)
    safe = ssl.create_default_context()
    try:
        with smtplib.SMTP_SSL(box["host"], box["port"], timeout=15, context=safe) if box["security"] == "ssl" else smtplib.SMTP(box["host"], box["port"], timeout=15) as link:
            if box["security"] == "starttls":
                link.starttls(context=safe)
            if box["password"]:
                link.login(box["user"], box["password"])
            link.send_message(note)
    except smtplib.SMTPAuthenticationError:
        raise No("The mail server did not accept the name and password. Most mail services want an app password here, not the one you sign in with yourself.") from None
    except smtplib.SMTPNotSupportedError:
        raise No("The mail server does not take a password this way. Try another kind of security.") from None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as e:
        said = getattr(e, "smtp_error", b"") or next(iter(getattr(e, "recipients", {}).values()), (0, b""))[1]
        raise No(f"The mail server refused the message: {said.decode(errors='replace')[:200]}") from None
    except ssl.SSLError:
        raise No("The security does not fit this port. Port 465 goes with SSL, port 587 with STARTTLS.") from None
    except socket.gaierror:
        raise No("There is no mail server with this name.") from None
    except (OSError, smtplib.SMTPException):
        raise No("The mail server does not answer. Check its name, the port and the kind of security.") from None
