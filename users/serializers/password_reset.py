from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from users.models import User
from users.models.otp import EmailOTP, OTPError


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate(self, attrs):
        # Never reveal whether the account exists — view no-ops on None.
        attrs["user"] = User.objects.filter(email=attrs["email"]).first()
        return attrs


class ForgotPasswordVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)

    default_error_messages = {"invalid": "Invalid code."}

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"]).first()
        otp = user and EmailOTP.objects.latest_active(
            user, EmailOTP.Purpose.PASSWORD_RESET
        )
        if not otp:
            self.fail("invalid")
        try:
            otp.verify(attrs["code"])
        except OTPError as exc:
            raise serializers.ValidationError(str(exc))
        attrs["otp"] = otp
        return attrs


class ResetPasswordSerializer(serializers.Serializer):
    reset_token = serializers.UUIDField()
    new_password = serializers.CharField(validators=[validate_password])

    default_error_messages = {"invalid": "Invalid or expired reset token."}

    def validate(self, attrs):
        otp = EmailOTP.objects.filter(
            reset_token=attrs["reset_token"],
            purpose=EmailOTP.Purpose.PASSWORD_RESET,
            is_used=False,
            expires_at__gt=timezone.now(),
        ).first()
        if not otp:
            self.fail("invalid")
        attrs["otp"] = otp
        return attrs

    def save(self, **kwargs):
        otp = self.validated_data["otp"]
        user = otp.user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        otp.mark_used()
        return user
