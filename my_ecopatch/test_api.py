from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from main.models import Profile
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

    def test_owner_can_create_read_update_and_delete_patch(self):
        owner = get_user_model().objects.create_user(username='gardener')
        Profile.objects.update_or_create(user=owner, defaults={'city': 'Depok'})
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {Token.objects.create(user=owner).key}')

        created = self.client.post(reverse('api_ecopatch_list'), {
            'name': 'Teras', 'space_type': 'terrace', 'size_m2': 2, 'city': 'Bogor',
        }, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['city'], 'Depok')
        detail = reverse('api_ecopatch_detail', args=[created.data['id']])
        self.assertEqual(self.client.get(detail).status_code, 200)
        invalid = self.client.patch(detail, {'size_m2': 0}, format='json')
        self.assertEqual(invalid.status_code, 400)
        edited = self.client.patch(detail, {'name': 'Teras baru'}, format='json')
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.data['name'], 'Teras baru')
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.client.get(detail).status_code, 404)

    def test_other_user_cannot_read_edit_or_delete_patch(self):
        users = get_user_model().objects
        owner = users.create_user(username='private-owner')
        other = users.create_user(username='other-user')
        patch = EcoPatch.objects.create(owner=owner, name='Pribadi', space_type='balcony')
        self.client.force_authenticate(user=other)
        detail = reverse('api_ecopatch_detail', args=[patch.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.patch(detail, {'name': 'Ubah'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(detail).status_code, 404)
        self.assertTrue(EcoPatch.objects.filter(pk=patch.pk, name='Pribadi').exists())
