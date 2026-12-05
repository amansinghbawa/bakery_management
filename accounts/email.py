"""Signed verification links and notice emails (design.md 5.1). No tokens are stored."""

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail

SALT = "accounts.email-verify"


def make_verification_token(user) -> str:
    return signing.TimestampSigner(salt=SALT).sign(str(user.pk))


def read_verification_token(token: str) -> int:
    max_age = settings.EMAIL_VERIFY_HOURS * 3600
    # Raises BadSignature (SignatureExpired is a subclass); the view maps it to invalid_token.
    return int(signing.TimestampSigner(salt=SALT).unsign(token, max_age=max_age))


def send_verification_email(user) -> None:
    token = make_verification_token(user)
    link = f"{settings.APP_BASE_URL}/api/v1/auth/verify-email/?token={token}"
    send_mail(
        subject="Verify your Bakery account",
        message=f"Confirm your email address: {link}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )


def send_existing_account_notice(user) -> None:
    send_mail(
        subject="Bakery account already exists",
        message=(
            "Someone tried to register with this email address. If it was you, sign in instead. "
            "If it was not you, ignore this message."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )


def send_lock_notice(user) -> None:
    send_mail(
        subject="Bakery account temporarily locked",
        message=(
            f"Your account was locked for {settings.LOGIN_LOCK_MINUTES} minutes after repeated "
            "failed sign-in attempts. If this was not you, contact the bakery."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )
