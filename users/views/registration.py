import logging

from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import EmailOTP
from users.serializers import (
    RegisterSerializer,
    ResendOTPSerializer,
    UserSerializer,
    VerifyOTPSerializer,
)
from users.tasks import send_otp_email

logger = logging.getLogger("roam")


def issue_and_send_otp(user, purpose):
    """Issue a fresh OTP and queue its email after the surrounding
    transaction commits — the worker must never see an uncommitted row."""
    otp = EmailOTP.objects.issue(user, purpose)
    transaction.on_commit(lambda: send_otp_email.delay(otp.pk))
    return otp


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            user = serializer.save()
            issue_and_send_otp(user, EmailOTP.Purpose.REGISTRATION)
        logger.info("User %s registered, verification OTP queued", user.pk)
        return Response(
            {
                "detail": "Registered. Check your email for the verification code.",
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        serializer.validated_data["otp"].mark_used()
        user.is_verified = True
        user.save(update_fields=["is_verified"])
        logger.info("User %s verified their email", user.pk)
        return Response({"detail": "Email verified. You can now log in."})


class ResendOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        if user:
            with transaction.atomic():
                issue_and_send_otp(user, EmailOTP.Purpose.REGISTRATION)
        # Same response either way — no account enumeration.
        return Response({"detail": "If the account exists, a new code was sent."})
