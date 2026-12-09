"""Bentuk request dan response endpoint auth, hanya untuk dokumentasi Swagger/Redoc (tidak dipakai saat validasi)."""
from rest_framework import serializers


class RegisterRequest(serializers.Serializer):
    username = serializers.CharField()
    email = serializers.EmailField()
    password = serializers.CharField()


class LoginRequest(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


class GoogleLoginRequest(serializers.Serializer):
    id_token = serializers.CharField(help_text='ID token dari Google Sign-In (serverClientId = GOOGLE_CLIENT_ID).')


class UserPayload(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    is_staff = serializers.BooleanField()
    city = serializers.CharField()
    bio = serializers.CharField()
    whatsapp = serializers.CharField()
    instagram = serializers.CharField()


class AuthResponse(serializers.Serializer):
    token = serializers.CharField(help_text='Kirim sebagai header `Authorization: Token <token>`.')
    user = UserPayload()


class ProfileUpdateRequest(serializers.Serializer):
    first_name = serializers.CharField(required=False)
    last_name = serializers.CharField(required=False)
    email = serializers.EmailField(required=False)
    city = serializers.CharField(required=False)
    bio = serializers.CharField(required=False)
    whatsapp = serializers.CharField(required=False)
    instagram = serializers.CharField(required=False)
