from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password as run_password_validators
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.lockout import is_locked, record_failure, record_success
from accounts.models import User

MIN_PASSWORD_LENGTH = 12
INVALID_CREDENTIALS = "Invalid username or password."


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, min_length=MIN_PASSWORD_LENGTH, style={"input_type": "password"}
    )

    class Meta:
        model = User
        # No role field: a submitted role is ignored.
        fields = ["id", "username", "email", "password"]
        read_only_fields = ["id"]

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_password(self, value):
        run_password_validators(value)
        return value

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role  # informational only; views re-read the role from the database
        return token

    def validate(self, attrs):
        user = User.objects.filter(username=attrs[self.username_field]).first()
        if user is None:
            make_password(attrs["password"])  # spend similar time as a real check
            raise AuthenticationFailed(INVALID_CREDENTIALS)
        if is_locked(user):  # the lock is checked before the password
            raise AuthenticationFailed(INVALID_CREDENTIALS)
        if not user.check_password(attrs["password"]) or not user.is_active:
            record_failure(user.pk)
            raise AuthenticationFailed(INVALID_CREDENTIALS)
        record_success(user.pk)
        refresh = self.get_token(user)
        return {"refresh": str(refresh), "access": str(refresh.access_token)}


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "role"]
        # Only username can be changed here. Role and email are not editable through the API.
        read_only_fields = ["id", "email", "role"]
