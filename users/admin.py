from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from users.models import EmailOTP, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ["email", "username", "role", "is_verified", "is_active"]
    list_filter = ["role", "is_verified", "is_staff"]
    ordering = ["email"]
    search_fields = ["email", "username"]
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Roam", {"fields": ("role", "is_verified", "bio", "home_country")}),
    )


@admin.register(EmailOTP)
class EmailOTPAdmin(admin.ModelAdmin):
    list_display = ["user", "purpose", "is_used", "attempts", "expires_at"]
    list_filter = ["purpose", "is_used"]
    readonly_fields = ["code", "reset_token"]
