from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """Custom user model. Role and verification fields are added in task 02."""
