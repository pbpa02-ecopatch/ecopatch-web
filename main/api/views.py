"""Auth dan profil untuk aplikasi mobile: register, login, logout, me (`/api/auth/...`).

Mobile memakai token DRF, bukan sesi. Aturan validasi memakai ulang form web (RegisterForm, UserForm, BioForm,
ContactForm), jadi akun dan profil dari app mengikuti aturan yang sama dengan situs. Bentuk error validasi
mengikuti konvensi API: 400 dengan `{"field": ["pesan"]}`.
"""
from django.conf import settings
from django.contrib.auth import authenticate
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from main.auth_forms import RegisterForm
from main.forms import BioForm, ContactForm, UserForm
from main.api import docs
from main.google_auth import GoogleAuthError, user_for_claims, verify_id_token
from main.models import Profile


def form_errors(form):
    """Error form Django dalam bentuk DRF: {"field": ["pesan", ...]}. Error lintas field jadi non_field_errors."""
    return {
        ('non_field_errors' if field == '__all__' else field): [str(error) for error in errors]
        for field, errors in form.errors.items()
    }


def user_payload(user):
    """Data user + profil. `is_staff` dipakai app untuk menampilkan tombol kelola admin."""
    profile = Profile.objects.filter(user=user).first()
    return {
        'id': user.pk,
        'username': user.get_username(),
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'is_staff': user.is_staff,
        'city': profile.city if profile else '',
        'bio': profile.bio if profile else '',
        'whatsapp': profile.whatsapp if profile else '',
        'instagram': profile.instagram if profile else '',
    }


def auth_response(user, http_status=status.HTTP_200_OK):
    token, _ = Token.objects.get_or_create(user=user)
    return Response({'token': token.key, 'user': user_payload(user)}, status=http_status)


@extend_schema(request=docs.RegisterRequest, responses={201: docs.AuthResponse}, summary='Daftar akun baru', auth=[])
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        data = request.data
        password = data.get('password', '')
        # RegisterForm meminta password1 dan password2; API cukup satu `password`.
        form = RegisterForm({
            'username': data.get('username', ''),
            'email': data.get('email', ''),
            'password1': password,
            'password2': password,
        })
        if not form.is_valid():
            errors = form_errors(form)
            if 'password2' in errors:
                errors.setdefault('password', errors.pop('password2'))
            if 'password1' in errors:
                errors['password'] = errors.pop('password1') + errors.get('password', [])
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        return auth_response(form.save(), status.HTTP_201_CREATED)


@extend_schema(request=docs.LoginRequest, responses={200: docs.AuthResponse}, summary='Masuk dengan username dan password', auth=[])
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        user = authenticate(
            request,
            username=str(request.data.get('username', '')),
            password=str(request.data.get('password', '')),
        )
        if user is None or not user.is_active:
            return Response(
                {'non_field_errors': ['Username atau password salah.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return auth_response(user)


@extend_schema(
    request=docs.GoogleLoginRequest,
    responses={200: docs.AuthResponse, 201: docs.AuthResponse},
    summary='Masuk atau daftar dengan Google',
    auth=[],
)
class GoogleLoginView(APIView):
    """Masuk atau daftar dengan Google dari app: terima ID token Google, kembalikan token DRF seperti login biasa."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'google'

    def post(self, request):
        if not settings.GOOGLE_CLIENT_ID:
            return Response(
                {'non_field_errors': ['Login dengan Google belum diaktifkan di server.']},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        raw_token = request.data.get('id_token', '')
        if not isinstance(raw_token, str) or not raw_token.strip():
            return Response({'id_token': ['Token Google wajib dikirim.']}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user, created = user_for_claims(verify_id_token(raw_token.strip()))
        except GoogleAuthError as error:
            return Response({'non_field_errors': [error.message]}, status=status.HTTP_400_BAD_REQUEST)
        return auth_response(user, status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class LogoutView(APIView):
    def post(self, request):
        # Token dihapus di server, jadi token yang tersimpan di perangkat langsung tidak berlaku lagi.
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    # Kolom yang boleh diubah lewat PATCH, dikelompokkan per form web yang memvalidasinya.
    USER_FIELDS = ('first_name', 'last_name', 'email')
    BIO_FIELDS = ('city', 'bio')
    CONTACT_FIELDS = ('whatsapp', 'instagram')

    @extend_schema(responses=docs.UserPayload, summary='Akun dan profil yang sedang masuk')
    def get(self, request):
        return Response(user_payload(request.user))

    @extend_schema(
        request=docs.ProfileUpdateRequest,
        responses=docs.UserPayload,
        summary='Ubah akun dan profil (hanya kolom yang dikirim yang berubah)',
    )
    def patch(self, request):
        user = request.user
        profile, _ = Profile.objects.get_or_create(user=user)
        current = user_payload(user)

        # Hanya form yang kolomnya dikirim yang divalidasi; kolom lain dipertahankan. Dengan begitu mengubah kota
        # tidak gagal hanya karena email akun Google masih kosong.
        forms = []
        for form_class, instance, names in (
            (UserForm, user, self.USER_FIELDS),
            (BioForm, profile, self.BIO_FIELDS),
            (ContactForm, profile, self.CONTACT_FIELDS),
        ):
            if any(name in request.data for name in names):
                data = {name: request.data.get(name, current[name]) for name in names}
                forms.append(form_class(data, instance=instance))

        errors = {}
        for form in forms:
            if not form.is_valid():
                errors.update(form_errors(form))
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)

        for form in forms:
            form.save()
        return Response(user_payload(user))
