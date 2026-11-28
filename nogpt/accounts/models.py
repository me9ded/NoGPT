from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Project user model.

    Defined from the start so the user model can evolve without a painful
    migration later. Email is the login identifier and must be unique.
    Passwords are stored by Django's hashers (PBKDF2 by default), never in
    plaintext.
    """

    email = models.EmailField("email address", unique=True)

    def __str__(self) -> str:
        return self.email or self.username
