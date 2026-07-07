import logging

from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.models import EmailOTP
from users.serializers import (
    ForgotPasswordSerializer,
    ForgotPasswordVerifySerializer,
    ResetPasswordSerializer,
)
from users.views.registration import issue_and_send_otp

logger = logging.getLogger("roam")


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        if user:
            with transaction.atomic():
                issue_and_send_otp(user, EmailOTP.Purpose.PASSWORD_RESET)
            logger.info("Password reset OTP queued for user %s", user.pk)
        return Response({"detail": "If the account exists, a reset code was sent."})


class ForgotPasswordVerifyView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.validated_data["otp"].issue_reset_token()
        return Response({"reset_token": str(token)})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        logger.info("Password reset completed for user %s", user.pk)
        return Response({"detail": "Password updated. You can now log in."})
