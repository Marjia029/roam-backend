from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Stock JWT login (USERNAME_FIELD is email) + verified-email gate.

    Bad credentials stay 401 (AuthenticationFailed); a valid but unverified
    account is 403 (PermissionDenied) — authenticated but not allowed.
    """

    def validate(self, attrs):
        data = super().validate(attrs)
        if not self.user.is_verified:
            raise PermissionDenied("Email is not verified.")
        return data


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def save(self, **kwargs):
        try:
            RefreshToken(self.validated_data["refresh"]).blacklist()
        except TokenError:
            raise serializers.ValidationError("Invalid or expired refresh token.")
