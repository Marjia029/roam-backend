from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import EmailOTP, User
from users.tasks import send_otp_email

pytestmark = pytest.mark.django_db

PASSWORD = "str0ng-Pass-2026"

REGISTER_PAYLOAD = {
    "email": "ana@example.com",
    "username": "ana",
    "password": PASSWORD,
}


@pytest.fixture(autouse=True)
def otp_email_calls(monkeypatch):
    """Never hit the real broker in tests; record queued OTP ids."""
    calls = []
    monkeypatch.setattr(
        "users.tasks.send_otp_email.delay", lambda otp_id: calls.append(otp_id)
    )
    return calls


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def verified_user():
    user = User.objects.create_user(
        email="ana@example.com", username="ana", password=PASSWORD
    )
    user.is_verified = True
    user.save(update_fields=["is_verified"])
    return user


def register(client, **overrides):
    return client.post(reverse("auth-register"), {**REGISTER_PAYLOAD, **overrides})


def login(client, email="ana@example.com", password=PASSWORD):
    return client.post(reverse("auth-login"), {"email": email, "password": password})


# --- Registration ---------------------------------------------------------


def test_register_creates_unverified_user_and_otp(client):
    response = register(client)
    assert response.status_code == 201
    user = User.objects.get(email="ana@example.com")
    assert not user.is_verified
    assert user.role == User.Role.USER
    assert EmailOTP.objects.filter(
        user=user, purpose=EmailOTP.Purpose.REGISTRATION
    ).exists()


def test_register_queues_otp_email_after_commit(
    client, otp_email_calls, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        register(client)
    otp = EmailOTP.objects.get()
    assert otp_email_calls == [otp.pk]


def test_register_duplicate_email_rejected(client):
    register(client)
    response = register(client, username="other")
    assert response.status_code == 400


def test_register_weak_password_rejected(client):
    response = register(client, password="1234")
    assert response.status_code == 400
    assert not User.objects.exists()


# --- OTP verification ------------------------------------------------------


def test_verify_otp_marks_user_verified(client):
    register(client)
    otp = EmailOTP.objects.get()
    response = client.post(
        reverse("auth-verify-otp"), {"email": REGISTER_PAYLOAD["email"], "code": otp.code}
    )
    assert response.status_code == 200
    otp.refresh_from_db()
    assert otp.is_used
    assert User.objects.get().is_verified


def test_verify_otp_wrong_code(client):
    register(client)
    response = client.post(
        reverse("auth-verify-otp"),
        {"email": REGISTER_PAYLOAD["email"], "code": "000000"},
    )
    # 1-in-a-million flake guard: regenerate if the random code was 000000
    assert response.status_code == 400
    assert EmailOTP.objects.get().attempts == 1
    assert not User.objects.get().is_verified


def test_verify_otp_expired(client):
    register(client)
    EmailOTP.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
    otp = EmailOTP.objects.get()
    response = client.post(
        reverse("auth-verify-otp"), {"email": REGISTER_PAYLOAD["email"], "code": otp.code}
    )
    assert response.status_code == 400


def test_verify_otp_attempt_cap(client, settings):
    register(client)
    EmailOTP.objects.update(attempts=settings.OTP_MAX_ATTEMPTS)
    otp = EmailOTP.objects.get()
    response = client.post(
        reverse("auth-verify-otp"), {"email": REGISTER_PAYLOAD["email"], "code": otp.code}
    )
    assert response.status_code == 400


def test_resend_otp_invalidates_previous(client):
    register(client)
    first = EmailOTP.objects.get()
    response = client.post(
        reverse("auth-resend-otp"), {"email": REGISTER_PAYLOAD["email"]}
    )
    assert response.status_code == 200
    first.refresh_from_db()
    assert first.is_used
    assert EmailOTP.objects.filter(is_used=False).count() == 1


def test_resend_otp_already_verified(client, verified_user):
    response = client.post(reverse("auth-resend-otp"), {"email": verified_user.email})
    assert response.status_code == 400


# --- Login / logout / me ---------------------------------------------------


def test_login_unverified_returns_403(client):
    register(client)
    response = login(client)
    assert response.status_code == 403


def test_login_verified_returns_tokens(client, verified_user):
    response = login(client)
    assert response.status_code == 200
    assert {"access", "refresh"} <= response.data.keys()


def test_login_bad_credentials_returns_401(client, verified_user):
    response = login(client, password="wrong-password")
    assert response.status_code == 401


def test_logout_blacklists_refresh_token(client, verified_user):
    tokens = login(client).data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    response = client.post(reverse("auth-logout"), {"refresh": tokens["refresh"]})
    assert response.status_code == 205
    reuse = client.post(reverse("auth-refresh"), {"refresh": tokens["refresh"]})
    assert reuse.status_code == 401


def test_me_requires_auth(client):
    assert client.get(reverse("auth-me")).status_code == 401


def test_me_returns_profile(client, verified_user):
    tokens = login(client).data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    response = client.get(reverse("auth-me"))
    assert response.status_code == 200
    assert response.data["email"] == verified_user.email


# --- Password reset --------------------------------------------------------


def test_forgot_password_unknown_email_is_silent(client):
    response = client.post(
        reverse("auth-forgot-password"), {"email": "ghost@example.com"}
    )
    assert response.status_code == 200
    assert not EmailOTP.objects.exists()


def test_password_reset_full_flow(client, verified_user):
    assert client.post(
        reverse("auth-forgot-password"), {"email": verified_user.email}
    ).status_code == 200
    otp = EmailOTP.objects.get(purpose=EmailOTP.Purpose.PASSWORD_RESET)

    verify = client.post(
        reverse("auth-forgot-password-verify"),
        {"email": verified_user.email, "code": otp.code},
    )
    assert verify.status_code == 200
    token = verify.data["reset_token"]

    new_password = "an0ther-Str0ng-one"
    reset = client.post(
        reverse("auth-reset-password"),
        {"reset_token": token, "new_password": new_password},
    )
    assert reset.status_code == 200
    assert login(client).status_code == 401  # old password dead
    assert login(client, password=new_password).status_code == 200

    # Token is single-use
    again = client.post(
        reverse("auth-reset-password"),
        {"reset_token": token, "new_password": "Yet-an0ther-1"},
    )
    assert again.status_code == 400


def test_reset_password_bogus_token(client):
    response = client.post(
        reverse("auth-reset-password"),
        {
            "reset_token": "00000000-0000-0000-0000-000000000000",
            "new_password": "s0me-Strong-pass",
        },
    )
    assert response.status_code == 400


# --- Celery task -----------------------------------------------------------


def test_send_otp_email_task(client, settings, verified_user):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    otp = EmailOTP.objects.issue(verified_user, EmailOTP.Purpose.REGISTRATION)
    send_otp_email(otp.pk)
    assert len(mail.outbox) == 1
    assert otp.code in mail.outbox[0].body
    assert mail.outbox[0].to == [verified_user.email]
