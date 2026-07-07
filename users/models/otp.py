import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import TimestampedModel


class OTPError(Exception):
    """Raised when an OTP fails verification. Message is safe to show the client."""


class EmailOTPManager(models.Manager):
    def issue(self, user, purpose):
        """Invalidate previous unused OTPs for this user+purpose, create a fresh one."""
        self.filter(user=user, purpose=purpose, is_used=False).update(is_used=True)
        return self.create(
            user=user,
            purpose=purpose,
            code=f"{secrets.randbelow(1_000_000):06d}",
            expires_at=timezone.now()
            + timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
        )

    def latest_active(self, user, purpose):
        return (
            self.filter(user=user, purpose=purpose, is_used=False)
            .order_by("-created_at")
            .first()
        )


class EmailOTP(TimestampedModel):
    class Purpose(models.TextChoices):
        REGISTRATION = "registration", "Registration"
        PASSWORD_RESET = "password_reset", "Password reset"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="otps"
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    code = models.CharField(max_length=6)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)
    # Issued only after a successful PASSWORD_RESET verification (step 2 of reset).
    reset_token = models.UUIDField(null=True, blank=True, unique=True)

    objects = EmailOTPManager()

    def __str__(self):
        return f"{self.purpose} OTP for {self.user}"

    def verify(self, code):
        """All OTP acceptance rules in one place. Raises OTPError on failure."""
        if self.is_used:
            raise OTPError("This code has already been used.")
        if timezone.now() > self.expires_at:
            raise OTPError("This code has expired. Request a new one.")
        if self.attempts >= settings.OTP_MAX_ATTEMPTS:
            raise OTPError("Too many attempts. Request a new code.")
        self.attempts += 1
        self.save(update_fields=["attempts"])
        if not secrets.compare_digest(self.code, code):
            raise OTPError("Invalid code.")

    def issue_reset_token(self):
        self.reset_token = uuid.uuid4()
        self.save(update_fields=["reset_token"])
        return self.reset_token

    def mark_used(self):
        self.is_used = True
        self.save(update_fields=["is_used"])
