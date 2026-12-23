"""Account emails: verify an address, reset a password.

With no SMTP_HOST (development) the link is written to the API log instead of being
sent. The log line masks the address. Passwords never go anywhere near here.
"""

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.branding import get_brand
from app.accounts.security import mask_email
from app.config import settings

logger = logging.getLogger(__name__)


def _send_smtp(message: EmailMessage) -> None:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        password = settings.smtp_password.get_secret_value()
        if settings.smtp_user and password:
            smtp.login(settings.smtp_user, password)
        smtp.send_message(message)


async def send_email(to: str, subject: str, body: str, link: str | None = None) -> None:
    if not settings.smtp_host:
        # Development: the link goes to the log so you can click it.
        logger.warning("DEV EMAIL to %s: %s%s", mask_email(to), subject, f" | link: {link}" if link else "")
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        await asyncio.to_thread(_send_smtp, message)
    except Exception as exc:  # never let an email failure leak details or break sign up
        logger.error("Could not send email to %s: %s", mask_email(to), type(exc).__name__)


def _footer() -> str:
    return "\n\nIf you did not ask for this, you can ignore this email.\n"


async def send_verify_email(to: str, link: str) -> None:
    minutes = int(settings.email_link_minutes)
    await send_email(
        to,
        f"Confirm your email for {get_brand().name}",
        f"Open this link to confirm your email address. It works once, for {minutes} minutes:\n\n{link}{_footer()}",
        link,
    )


async def send_reset_email(to: str, link: str) -> None:
    minutes = int(settings.email_link_minutes)
    await send_email(
        to,
        f"Reset your {get_brand().name} password",
        f"Open this link to choose a new password. It works once, for {minutes} minutes:\n\n{link}{_footer()}",
        link,
    )


async def send_already_registered_email(to: str) -> None:
    await send_email(
        to,
        f"You already have a {get_brand().name} account",
        "Someone tried to sign up with this email address, which already has an account. "
        "If it was you, sign in, or use 'Forgot password' to choose a new password." + _footer(),
    )
