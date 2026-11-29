"""Tests untuk endpoint auth mobile (`/api/auth/...`)."""
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import Profile

FAST_HASHER = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
GOOD = {"username": "salwa", "email": "salwa@example.com", "password": "kebun-Hijau-2026"}


@FAST_HASHER
class AuthApiTests(TestCase):
    def setUp(self):
        cache.clear()  # batas percobaan login/daftar memakai cache
        self.api = APIClient()

    def login_as(self, user):
        self.api.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")

    def test_register_returns_a_token_and_the_user(self):
        response = self.api.post("/api/auth/register/", GOOD, format="json")

        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="salwa")
        self.assertEqual(response.data["token"], Token.objects.get(user=user).key)
        self.assertEqual(response.data["user"]["username"], "salwa")
        self.assertFalse(response.data["user"]["is_staff"])

    def test_register_validation_errors_are_per_field(self):
        User.objects.create_user("lama", email="salwa@example.com", password="x")
        response = self.api.post(
            "/api/auth/register/", {"username": "", "email": "salwa@example.com", "password": "123"}, format="json"
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)
        self.assertIn("email", response.data)
        self.assertIn("password", response.data)
        self.assertNotIn("password1", response.data)
        self.assertEqual(User.objects.count(), 1)

    def test_login_with_right_and_wrong_password(self):
        User.objects.create_user("salwa", password="kebun-Hijau-2026")

        ok = self.api.post("/api/auth/login/", {"username": "salwa", "password": "kebun-Hijau-2026"}, format="json")
        bad = self.api.post("/api/auth/login/", {"username": "salwa", "password": "salah"}, format="json")

        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.data["token"])
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data["non_field_errors"], ["Username atau password salah."])

    def test_login_reuses_the_same_token(self):
        User.objects.create_user("salwa", password="kebun-Hijau-2026")
        body = {"username": "salwa", "password": "kebun-Hijau-2026"}
        first = self.api.post("/api/auth/login/", body, format="json").data["token"]
        second = self.api.post("/api/auth/login/", body, format="json").data["token"]
        self.assertEqual(first, second)

    def test_inactive_user_cannot_log_in(self):
        User.objects.create_user("salwa", password="kebun-Hijau-2026", is_active=False)
        response = self.api.post("/api/auth/login/", {"username": "salwa", "password": "kebun-Hijau-2026"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_login_is_rate_limited(self):
        body = {"username": "salwa", "password": "salah"}
        codes = [self.api.post("/api/auth/login/", body, format="json").status_code for _ in range(21)]
        self.assertEqual(codes[:20], [400] * 20)
        self.assertEqual(codes[20], 429)

    def test_logout_deletes_the_token(self):
        user = User.objects.create_user("salwa", password="x")
        self.login_as(user)

        self.assertEqual(self.api.post("/api/auth/logout/").status_code, 204)

        self.assertFalse(Token.objects.filter(user=user).exists())
        self.assertEqual(self.api.get("/api/auth/me/").status_code, 401)

    def test_me_requires_a_token(self):
        self.assertEqual(APIClient().get("/api/auth/me/").status_code, 401)

    def test_me_returns_user_and_profile(self):
        user = User.objects.create_user("admin", email="a@example.com", password="x", is_staff=True)
        Profile.objects.create(user=user, city="Bogor", whatsapp="6281234567890", instagram="kebunku")
        self.login_as(user)

        data = self.api.get("/api/auth/me/").data

        self.assertEqual(
            (data["username"], data["is_staff"], data["city"], data["whatsapp"], data["instagram"]),
            ("admin", True, "Bogor", "6281234567890", "kebunku"),
        )

    def test_patch_me_updates_city_and_normalises_contact(self):
        user = User.objects.create_user("salwa", email="s@example.com", password="x")
        self.login_as(user)

        response = self.api.patch(
            "/api/auth/me/", {"city": "Bandung", "whatsapp": "0812 3456 7890", "instagram": "@KebunKu"}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        profile = Profile.objects.get(user=user)
        self.assertEqual((profile.city, profile.whatsapp, profile.instagram), ("Bandung", "6281234567890", "kebunku"))
        self.assertEqual(response.data["city"], "Bandung")

    def test_patch_me_rejects_unknown_city_and_bad_contact(self):
        user = User.objects.create_user("salwa", email="s@example.com", password="x")
        self.login_as(user)

        response = self.api.patch("/api/auth/me/", {"city": "Atlantis", "whatsapp": "abc"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("city", response.data)
        self.assertIn("whatsapp", response.data)

    def test_patch_city_works_even_when_the_account_has_no_email(self):
        user = User.objects.create_user("google-user", password=None)  # akun Google tanpa email tersimpan
        self.login_as(user)
        response = self.api.patch("/api/auth/me/", {"city": "Depok"}, format="json")
        self.assertEqual(response.status_code, 200)
