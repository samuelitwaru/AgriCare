from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import User


def normalize_email(value):
    """Emails double as usernames, so they are compared and stored in one
    canonical form (trimmed, lowercased) to stop "Jane@x.com" and
    "jane@x.com" becoming two different accounts."""
    return value.strip().lower()


def validate_unique_email(email, exclude_pk=None):
    taken = User.objects.filter(username__iexact=email) | User.objects.filter(email__iexact=email)
    if exclude_pk is not None:
        taken = taken.exclude(pk=exclude_pk)
    if taken.exists():
        raise serializers.ValidationError("An account with this email already exists.")
    return email


class UserSerializer(serializers.ModelSerializer):
    """Profile read/update. `username` is always derived from `email`, so it
    is read-only here; changing the email moves the username with it."""

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "phone_number",
            "preferred_language",
            "organization",
        ]
        read_only_fields = ["id", "username", "role"]

    def validate_email(self, value):
        email = normalize_email(value)
        if not email:
            raise serializers.ValidationError("Email is required.")
        return validate_unique_email(email, exclude_pk=self.instance.pk if self.instance else None)

    def update(self, instance, validated_data):
        if "email" in validated_data:
            validated_data["username"] = validated_data["email"]
        return super().update(instance, validated_data)


class RegisterSerializer(serializers.ModelSerializer):
    """Public farmer self-registration: first name, last name, email and
    password. The email is used as the username, so farmers log in with it.

    Role is deliberately not settable here - it always defaults to farmer
    (the model default); extension agents, institution admins, and platform
    admins are provisioned separately (Django admin, or a future
    authenticated invite flow), never by a caller choosing their own role.
    """

    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "email",
            "password",
            "phone_number",
            "preferred_language",
            "organization",
        ]

    def validate_email(self, value):
        return validate_unique_email(normalize_email(value))

    def validate_first_name(self, value):
        return value.strip()

    def validate_last_name(self, value):
        return value.strip()

    def validate(self, attrs):
        # Run Django's password validators against a user built from the
        # submitted details, so similarity checks (password == name/email)
        # actually have something to compare against.
        candidate = User(
            username=attrs["email"],
            email=attrs["email"],
            first_name=attrs["first_name"],
            last_name=attrs["last_name"],
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(username=validated_data["email"], **validated_data)
        user.set_password(password)
        user.save()
        return user


class LoginSerializer(serializers.Serializer):
    """Farmers log in with their email. `username` is still accepted so
    accounts created before email-as-username (e.g. staff made with
    createsuperuser) can sign in too."""

    email = serializers.CharField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(style={"input_type": "password"}, trim_whitespace=False)

    def validate(self, attrs):
        identifier = (attrs.get("email") or attrs.get("username") or "").strip()
        if not identifier:
            raise serializers.ValidationError({"email": ["Email is required."]})

        # Registered farmers have username == lowercased email.
        lookup = normalize_email(identifier) if "@" in identifier else identifier
        user = authenticate(request=self.context.get("request"), username=lookup, password=attrs["password"])
        if user is None:
            raise serializers.ValidationError("Unable to log in with the provided email and password.")
        attrs["user"] = user
        return attrs
