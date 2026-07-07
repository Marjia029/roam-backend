from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from users.models import User
from users.models.otp import EmailOTP, OTPError


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, validators=[validate_password]
    )

    class Meta:
        model = User
        fields = ["email", "username", "password", "first_name", "last_name"]

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class VerifyOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)

    default_error_messages = {"invalid": "Invalid code."}

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"]).first()
        otp = user and EmailOTP.objects.latest_active(
            user, EmailOTP.Purpose.REGISTRATION
        )
        if not otp:
            self.fail("invalid")  # generic — no account enumeration
        try:
            otp.verify(attrs["code"])
        except OTPError as exc:
            raise serializers.ValidationError(str(exc))
        attrs["user"], attrs["otp"] = user, otp
        return attrs


class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate(self, attrs):
        user = User.objects.filter(email=attrs["email"]).first()
        if user and user.is_verified:
            raise serializers.ValidationError("This account is already verified.")
        attrs["user"] = user  # may be None — view stays silent about it
        return attrs
