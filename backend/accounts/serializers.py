"""
Serializers turn JSON from the browser into checked Python data, and
model objects back into JSON. Validation lives here, not in the views.
"""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    """What the website is allowed to see about the logged-in user."""

    class Meta:
        model = User
        fields = ["id", "email", "username", "date_joined", "is_demo"]
        read_only_fields = fields


class SignupSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    class Meta:
        model = User
        fields = ["email", "username", "password"]
        extra_kwargs = {"username": {"required": False}}

    def validate_email(self, value):
        email = User.objects.normalize_email(value)
        # Case-insensitive check, so Ana@x.com and ana@x.com are one account.
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        # Run Django's password rules (length, too common, all digits,
        # too close to the email). They need the user to compare against.
        candidate = User(email=attrs["email"], username=attrs.get("username", ""))
        validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        # authenticate() checks the password hash and that the account is
        # active. The same message for every failure, so nobody can probe
        # which emails have accounts.
        user = authenticate(
            request=self.context.get("request"),
            email=attrs["email"],
            password=attrs["password"],
        )
        if user is None:
            raise serializers.ValidationError("Email or password is incorrect.")
        attrs["user"] = user
        return attrs
