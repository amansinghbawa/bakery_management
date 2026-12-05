"""Signed verification links and notice emails (design.md 5.1). No tokens are stored.

A mail outage must not fail the request: the error is logged and the user can resend.
"""

import logging
import smtplib

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail

log = logging.getLogger(__name__)

SALT = "accounts.email-verify"


def make_verification_token(user) -> str:
    return signing.TimestampSigner(salt=SALT).sign(str(user.pk))


def read_verification_token(token: str) -> int:
    max_age = settings.EMAIL_VERIFY_HOURS * 3600
    # Raises BadSignature (SignatureExpired is a subclass); the view maps it to invalid_token.
    return int(signing.TimestampSigner(salt=SALT).unsign(token, max_age=max_age))


def _send(kind: str, user, subject: str, message: str) -> None:
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
        )
    except (smtplib.SMTPException, OSError) as exc:
        # Log the kind and user id only: the message body can hold a verification token.
        log.error("email send failed", extra={"kind": kind, "user_id": user.pk, "error": str(exc)})


def send_verification_email(user) -> None:
    token = make_verification_token(user)
    link = f"{settings.APP_BASE_URL}/api/v1/auth/verify-email/?token={token}"
    _send("verification", user, "Verify your Bakery account", f"Confirm your email address: {link}")


def send_existing_account_notice(user) -> None:
    _send(
        "existing_account",
        user,
        "Bakery account already exists",
        "Someone tried to register with this email address. If it was you, sign in instead. "
        "If it was not you, ignore this message.",
    )


def send_lock_notice(user) -> None:
    _send(
        "lock_notice",
        user,
        "Bakery account temporarily locked",
        f"Your account was locked for {settings.LOGIN_LOCK_MINUTES} minutes after repeated "
        "failed sign-in attempts. If this was not you, contact the bakery.",
    )
