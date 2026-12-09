"""Login with Google untuk aplikasi mobile.

Aplikasi mengambil ID token dari Google (paket `google_sign_in`, dengan `serverClientId` = `GOOGLE_CLIENT_ID`),
lalu mengirimkannya ke `POST /api/auth/google/`. Di sini token diperiksa ke Google, dan akun dicari atau dibuat
dengan aturan yang sama seperti login Google di web (`main/adapters.py`): akun Google hanya bergabung ke
akun EcoPatch yang emailnya sudah terverifikasi.
"""
import re

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

PROVIDER = 'google'

UNVERIFIED_EMAIL_MESSAGE = (
    'Email Google ini sudah dipakai sebuah akun EcoPatch yang emailnya belum terverifikasi. '
    'Masuk dengan username dan password, atau pakai Lupa password untuk memverifikasi emailnya.'
)


class GoogleAuthError(Exception):
    """Token tidak bisa dipakai. `message` aman ditampilkan ke pengguna."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def verify_id_token(raw_token):
    """Memeriksa tanda tangan, masa berlaku, dan audience token ke Google, lalu mengembalikan klaimnya."""
    try:
        claims = google_id_token.verify_oauth2_token(raw_token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except ValueError as error:
        raise GoogleAuthError('Token Google tidak valid atau sudah kedaluwarsa.') from error
    if not claims.get('sub'):
        raise GoogleAuthError('Token Google tidak valid.')
    if not claims.get('email') or not claims.get('email_verified'):
        raise GoogleAuthError('Email akun Google belum terverifikasi.')
    return claims


def _unique_username(email):
    """Username dari bagian depan email, dibuat unik dengan angka di belakangnya bila sudah dipakai."""
    User = get_user_model()
    base = re.sub(r'[^\w.@+-]', '', email.split('@')[0])[:30] or 'pekebun'
    candidate, number = base, 1
    while User.objects.filter(username__iexact=candidate).exists():
        number += 1
        candidate = f'{base}{number}'
    return candidate


@transaction.atomic
def user_for_claims(claims):
    """Mengembalikan `(user, created)` untuk klaim Google yang sudah terverifikasi."""
    User = get_user_model()
    uid, email = claims['sub'], claims['email'].strip()

    linked = SocialAccount.objects.filter(provider=PROVIDER, uid=uid).select_related('user').first()
    if linked:
        return _active(linked.user), False

    existing = User.objects.filter(email__iexact=email).first()
    if existing:
        if not EmailAddress.objects.filter(user=existing, email__iexact=email, verified=True).exists():
            raise GoogleAuthError(UNVERIFIED_EMAIL_MESSAGE)
        SocialAccount.objects.create(user=existing, provider=PROVIDER, uid=uid, extra_data=_extra(claims))
        return _active(existing), False

    user = User(
        username=_unique_username(email),
        email=email,
        first_name=(claims.get('given_name') or '')[:150],
        last_name=(claims.get('family_name') or '')[:150],
    )
    user.set_unusable_password()  # akun Google tidak punya password; bisa membuatnya lewat Lupa password
    user.save()
    EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    SocialAccount.objects.create(user=user, provider=PROVIDER, uid=uid, extra_data=_extra(claims))
    return user, True


def _active(user):
    if not user.is_active:
        raise GoogleAuthError('Akun ini dinonaktifkan.')
    return user


def _extra(claims):
    return {key: claims[key] for key in ('sub', 'email', 'name', 'given_name', 'family_name') if key in claims}
