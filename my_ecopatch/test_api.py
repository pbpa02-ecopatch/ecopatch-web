from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from main.models import Profile
from my_ecopatch.models import EcoPatch, PatchPlant
from plant_library.models import Plant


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


    def test_manage_plants_and_reject_requests_from_another_owner(self):
        users = get_user_model().objects
        owner = users.create_user(username='plant-owner')
        other = users.create_user(username='not-plant-owner')
        patch = EcoPatch.objects.create(owner=owner, name='Balkon', space_type='balcony')
        plant = Plant.objects.create(name='Bayam')
        url = reverse('api_patch_plant_list', args=[patch.pk])
        data = {'plant': plant.pk, 'quantity': 2, 'status': 'planned', 'planted_at': '2026-12-08'}

        self.client.force_authenticate(user=other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, data, format='json').status_code, 404)

        self.client.force_authenticate(user=owner)
        self.assertEqual(self.client.post(url, {**data, 'quantity': 0}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, {**data, 'plant': None}, format='json').status_code, 400)
        created = self.client.post(url, data, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['plant_name'], 'Bayam')
        listing = self.client.get(url)
        self.assertEqual(listing.data['results'][0]['quantity'], 2)

        detail = reverse('api_patch_plant_detail', args=[created.data['id']])
        self.client.force_authenticate(user=other)
        self.assertEqual(self.client.patch(detail, {'status': 'growing'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(detail).status_code, 404)

        self.client.force_authenticate(user=owner)
        self.assertEqual(self.client.patch(detail, {'status': 'invalid'}, format='json').status_code, 400)
        updated = self.client.patch(detail, {'status': 'growing'}, format='json')
        self.assertEqual(updated.data['status'], 'growing')
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.client.get(url).data['count'], 0)

    def test_hero_counts_quantities_and_uses_most_advanced_stage(self):
        owner = get_user_model().objects.create_user(username='hero-owner')
        patch = EcoPatch.objects.create(owner=owner, name='Balkon', space_type='balcony')
        empty = EcoPatch.objects.create(owner=owner, name='Teras', space_type='terrace')
        plant = Plant.objects.create(name='Cabai')
        PatchPlant.objects.create(patch=patch, plant=plant, quantity=3, status='growing')
        PatchPlant.objects.create(patch=patch, plant=plant, quantity=2, status='harvested')
        self.client.force_authenticate(user=owner)

        response = self.client.get(reverse('api_ecopatch_list'))
        self.assertEqual(response.status_code, 200)
        rows = {row['id']: row for row in response.data['results']}
        self.assertEqual(rows[patch.pk]['plant_count'], 5)
        self.assertEqual(rows[patch.pk]['growing_count'], 3)
        self.assertEqual(rows[patch.pk]['stage'], 'harvest')
        self.assertEqual(rows[patch.pk]['status_counts'], {'growing': 1, 'harvested': 1})
        self.assertEqual(rows[empty.pk]['status_counts'], {})
        detail = self.client.get(reverse('api_ecopatch_detail', args=[patch.pk]))
        self.assertEqual(detail.data['status_counts'], rows[patch.pk]['status_counts'])
        self.assertEqual(rows[empty.pk]['plant_count'], 0)
        self.assertEqual(rows[empty.pk]['stage'], 'bare')
