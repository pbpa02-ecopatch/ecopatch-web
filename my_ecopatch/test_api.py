from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from my_ecopatch.models import EcoPatch


class EcoPatchListAPITest(APITestCase):
    def test_guests_cannot_list_patches(self):
        response = self.client.get(reverse('api_ecopatch_list'))
        self.assertEqual(response.status_code, 401)

    def test_token_returns_only_owned_patches(self):
        users = get_user_model().objects
        owner = users.create_user(username='owner')
        other = users.create_user(username='other')
        patch = EcoPatch.objects.create(owner=owner, name='Balkon', space_type='balcony')
        EcoPatch.objects.create(owner=other, name='Pribadi', space_type='terrace')
        token = Token.objects.create(user=owner)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

        response = self.client.get(reverse('api_ecopatch_list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], patch.pk)
        self.assertEqual(response.data['results'][0]['space_type'], 'balcony')
