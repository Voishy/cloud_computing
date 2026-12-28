from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Admins(UserManager["Admin"]):
    """`createsuperuser` makes an admin with this."""

    def create_superuser(self, email: str, password: str | None = None, **more) -> "Admin":  # type: ignore[override]
        admin = self.model(email=email.strip().lower(), is_staff=True, is_superuser=True, **more)
        admin.set_password(password)
        admin.save(using=self._db)
        return admin


class Admin(AbstractUser):
    username = None  # type: ignore[assignment]
    email = models.EmailField(unique=True)  # in lower case
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ()  # type: ignore[assignment]
    objects = Admins()  # type: ignore[assignment,misc]
