from django.contrib.auth.models import AbstractUser
from django.db import models

from core.models import TimestampedModel
from users.managers import UserManager


class User(AbstractUser, TimestampedModel):
    """Roam traveler. Login is by email; username is the public handle."""

    class Role(models.TextChoices):
        USER = "user", "User"
        ADMIN = "admin", "Admin"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER)
    is_verified = models.BooleanField(default=False)
    bio = models.TextField(blank=True)
    home_country = models.CharField(max_length=2, blank=True)  # ISO 3166-1 alpha-2

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    objects = UserManager()

    def __str__(self):
        return self.username
