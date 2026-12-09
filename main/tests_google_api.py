"""POST /api/auth/google/: login Google untuk aplikasi mobile. Verifikasi ke Google di-mock (tanpa jaringan)."""
from unittest import mock

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from main.google_auth import GoogleAuthError, verify_id_token

User = get_user_model()

CLAIMS = {
    'sub': 'google-123',
    'email': 'salwa@example.com',
    'email_verified': True,
    'given_name': 'Salwa',
    'family_name': 'Putri',
    'name': 'Salwa Putri',
}


@override_settings(GOOGLE_CLIENT_ID='client-id.apps.googleusercontent.com')
class GoogleLoginApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = reverse('api_google')

    def post(self, claims=CLAIMS, token='token-google'):
        with mock.patch('main.api.views.verify_id_token', return_value=claims) as verify:
            response = self.client.post(self.url, {'id_token': token}, format='json')
        return response, verify

    def test_new_google_user_is_created_and_gets_a_token(self):
        response, verify = self.post()
        self.assertEqual(response.status_code, 201)
        verify.assert_called_once_with('token-google')
        self.assertTrue(response.data['token'])
        self.assertEqual(response.data['user']['email'], 'salwa@example.com')
        self.assertEqual(response.data['user']['first_name'], 'Salwa')
        user = User.objects.get(email='salwa@example.com')
        self.assertEqual(user.username, 'salwa')
        self.assertFalse(user.has_usable_password())
        self.assertTrue(EmailAddress.objects.get(user=user).verified)
        self.assertTrue(SocialAccount.objects.filter(user=user, provider='google', uid='google-123').exists())

    def test_returning_google_user_gets_200_and_the_same_account(self):
        self.post()
        response, _ = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_google_user_who_changed_email_is_still_found_by_google_id(self):
        self.post()
        response, _ = self.post({**CLAIMS, 'email': 'baru@example.com'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_username_gets_a_number_when_taken(self):
        User.objects.create_user('salwa', 'lain@example.com', 'rahasia-Kuat-1')
        response, _ = self.post()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['user']['username'], 'salwa2')

    def test_joins_existing_account_with_verified_email(self):
        user = User.objects.create_user('salwa_lama', 'salwa@example.com', 'rahasia-Kuat-1')
        EmailAddress.objects.create(user=user, email='salwa@example.com', verified=True, primary=True)
        response, _ = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user']['username'], 'salwa_lama')
        self.assertEqual(User.objects.count(), 1)
        self.assertTrue(SocialAccount.objects.filter(user=user, uid='google-123').exists())

    def test_refuses_existing_account_with_unverified_email(self):
        User.objects.create_user('salwa_lama', 'salwa@example.com', 'rahasia-Kuat-1')
        response, _ = self.post()
        self.assertEqual(response.status_code, 400)
        self.assertIn('belum terverifikasi', response.data['non_field_errors'][0])
        self.assertEqual(SocialAccount.objects.count(), 0)

    def test_inactive_account_cannot_sign_in(self):
        user = User.objects.create_user('salwa_lama', 'salwa@example.com', 'rahasia-Kuat-1', is_active=False)
        EmailAddress.objects.create(user=user, email='salwa@example.com', verified=True, primary=True)
        response, _ = self.post()
        self.assertEqual(response.status_code, 400)

    def test_invalid_token_is_a_400_without_creating_anything(self):
        with mock.patch('main.api.views.verify_id_token', side_effect=GoogleAuthError('Token Google tidak valid.')):
            response = self.client.post(self.url, {'id_token': 'sampah'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['non_field_errors'], ['Token Google tidak valid.'])
        self.assertEqual(User.objects.count(), 0)

    def test_missing_token_is_a_400(self):
        response = self.client.post(self.url, {}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('id_token', response.data)

    @override_settings(GOOGLE_CLIENT_ID='')
    def test_disabled_when_server_has_no_client_id(self):
        response = self.client.post(self.url, {'id_token': 'x'}, format='json')
        self.assertEqual(response.status_code, 503)

    def test_token_from_google_can_call_private_api(self):
        response, _ = self.post()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        me = self.client.get(reverse('api_me'))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data['email'], 'salwa@example.com')


@override_settings(GOOGLE_CLIENT_ID='client-id.apps.googleusercontent.com')
class VerifyIdTokenTests(TestCase):
    """Pemeriksaan klaim setelah Google menandatangani token; pemanggilan ke Google di-mock."""

    def verify(self, claims):
        with mock.patch('main.google_auth.google_id_token.verify_oauth2_token', return_value=claims) as google:
            result = verify_id_token('raw')
        google.assert_called_once()
        self.assertEqual(google.call_args.args[2], 'client-id.apps.googleusercontent.com')  # audience
        return result

    def test_accepts_verified_claims(self):
        self.assertEqual(self.verify(CLAIMS)['sub'], 'google-123')

    def test_rejects_unverified_email(self):
        with self.assertRaises(GoogleAuthError):
            self.verify({**CLAIMS, 'email_verified': False})

    def test_rejects_missing_email(self):
        with self.assertRaises(GoogleAuthError):
            self.verify({'sub': 'x', 'email_verified': True})

    def test_google_rejection_becomes_a_user_message(self):
        with mock.patch('main.google_auth.google_id_token.verify_oauth2_token', side_effect=ValueError('salah')):
            with self.assertRaises(GoogleAuthError) as caught:
                verify_id_token('raw')
        self.assertIn('tidak valid', caught.exception.message)
