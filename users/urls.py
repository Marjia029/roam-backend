from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from users import views

urlpatterns = [
    path("register", views.RegisterView.as_view(), name="auth-register"),
    path("verify-otp", views.VerifyOTPView.as_view(), name="auth-verify-otp"),
    path("resend-otp", views.ResendOTPView.as_view(), name="auth-resend-otp"),
    path("login", views.LoginView.as_view(), name="auth-login"),
    path("refresh", TokenRefreshView.as_view(), name="auth-refresh"),
    path(
        "forgot-password",
        views.ForgotPasswordView.as_view(),
        name="auth-forgot-password",
    ),
    path(
        "forgot-password/verify",
        views.ForgotPasswordVerifyView.as_view(),
        name="auth-forgot-password-verify",
    ),
    path(
        "reset-password",
        views.ResetPasswordView.as_view(),
        name="auth-reset-password",
    ),
    path("logout", views.LogoutView.as_view(), name="auth-logout"),
    path("me", views.MeView.as_view(), name="auth-me"),
]
