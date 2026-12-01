"""Uji endpoint API mobile: auth, kepemilikan data, filter, dan alur status listing."""

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from garden_journal.models import GardenJournal
from main.models import Profile
from my_ecopatch.models import EcoPatch
from plant_library.models import Plant
from seed_exchange.models import SeedExchange
from smart_care.models import CareTask


def make_plant(name='Cabai', **kwargs):
    data = {
        'name': name,
        'category': Plant.Category.VEGETABLES,
        'sunlight': Plant.Sunlight.FULL,
        'watering': Plant.Watering.MODERATE,
        'difficulty': Plant.Difficulty.EASY,
        'indoor_outdoor': Plant.Placement.OUTDOOR,
        'space_requirement': Plant.SpaceRequirement.BALCONY,
    }
    data.update(kwargs)
    return Plant.objects.create(**data)


class AuthApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_register_returns_token_and_profile(self):
        response = self.client.post(
            '/api/auth/register/',
            {'username': 'rina', 'email': 'rina@example.com', 'password': 'rahasia123'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['username'], 'rina')
        self.assertTrue(Token.objects.filter(user__username='rina').exists())

    def test_login_rejects_wrong_password(self):
        User.objects.create_user('rina', password='rahasia123')
        response = self.client.post(
            '/api/auth/login/', {'username': 'rina', 'password': 'salah'}, format='json'
        )
        self.assertEqual(response.status_code, 400)

    def test_login_returns_existing_token(self):
        user = User.objects.create_user('rina', password='rahasia123')
        token = Token.objects.create(user=user)
        response = self.client.post(
            '/api/auth/login/', {'username': 'rina', 'password': 'rahasia123'}, format='json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['token'], token.key)

    def test_me_requires_token_and_updates_profile(self):
        anonymous = self.client.get('/api/auth/me/')
        self.assertEqual(anonymous.status_code, 401)

        user = User.objects.create_user('rina', password='rahasia123')
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

        response = self.client.patch('/api/auth/me/', {'city': 'Depok'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['profile']['city'], 'Depok')

    def test_logout_deletes_token(self):
        user = User.objects.create_user('rina', password='rahasia123')
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 204)
        self.assertFalse(Token.objects.filter(user=user).exists())


class PlantApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        make_plant('Cabai', sunlight=Plant.Sunlight.FULL)
        make_plant('Bayam', sunlight=Plant.Sunlight.SHADE, category=Plant.Category.HERBS)

    def test_list_is_public_and_paginated(self):
        response = self.client.get('/api/plants/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)

    def test_filter_by_sunlight(self):
        response = self.client.get('/api/plants/?sunlight=shade')
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['name'], 'Bayam')

    def test_non_admin_cannot_create_plant(self):
        user = User.objects.create_user('rina', password='rahasia123')
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.post('/api/plants/', {'name': 'Baru'}, format='json')
        self.assertEqual(response.status_code, 403)


class EcoPatchApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('rina', password='rahasia123')
        self.other = User.objects.create_user('budi', password='rahasia123')
        self.token = Token.objects.create(user=self.user)
        self.plant = make_plant()
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    def test_city_falls_back_to_profile(self):
        profile, _ = Profile.objects.get_or_create(user=self.user)
        profile.city = 'Bandung'
        profile.save()
        response = self.client.post(
            '/api/ecopatches/',
            {'name': 'Balkon', 'space_type': 'balcony', 'sunlight': 'full'},
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['city'], 'Bandung')

    def test_only_own_patches_are_listed(self):
        EcoPatch.objects.create(owner=self.other, name='Punya Budi', space_type='balcony', city='Depok')
        EcoPatch.objects.create(owner=self.user, name='Punyaku', space_type='balcony', city='Depok')
        response = self.client.get('/api/ecopatches/')
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['name'], 'Punyaku')

    def test_add_plant_and_change_status(self):
        patch_obj = EcoPatch.objects.create(owner=self.user, name='Balkon', space_type='balcony', city='Depok')
        created = self.client.post(
            f'/api/ecopatches/{patch_obj.pk}/plants/',
            {'plant': self.plant.pk, 'quantity': 2},
            format='json',
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['plant_name'], 'Cabai')

        updated = self.client.patch(
            f"/api/patch-plants/{created.data['id']}/", {'status': 'growing'}, format='json'
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data['status'], 'growing')

    def test_recommendations_need_owner(self):
        patch_obj = EcoPatch.objects.create(owner=self.user, name='Balkon', space_type='balcony', city='Depok')
        response = self.client.get(f'/api/plants/recommendations/?patch={patch_obj.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)

        other_patch = EcoPatch.objects.create(owner=self.other, name='Punya Budi', space_type='balcony', city='Depok')
        forbidden = self.client.get(f'/api/plants/recommendations/?patch={other_patch.pk}')
        self.assertEqual(forbidden.status_code, 404)


class CareTaskApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('rina', password='rahasia123')
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    def test_complete_and_undo(self):
        task = CareTask.objects.create(user=self.user, plant_name='Cabai', task_type='watering')
        done = self.client.post(f'/api/care-tasks/{task.pk}/complete/')
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.data['status'], 'completed')

        undone = self.client.post(f'/api/care-tasks/{task.pk}/undo/')
        self.assertEqual(undone.data['status'], 'pending')

    def test_filter_completed(self):
        CareTask.objects.create(user=self.user, plant_name='Cabai', task_type='watering')
        CareTask.objects.create(
            user=self.user, plant_name='Tomat', task_type='pruning', status=CareTask.Status.COMPLETED
        )
        response = self.client.get('/api/care-tasks/?completed=true')
        self.assertEqual(response.data['count'], 1)


class WeatherApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('rina', password='rahasia123')
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

    @patch('api.views.weather_payload')
    def test_weather_uses_city_parameter(self, payload):
        payload.return_value = {'city': 'Bogor', 'available': True, 'daily': []}
        response = self.client.get('/api/weather/?city=Bogor')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['city'], 'Bogor')
        payload.assert_called_once_with('Bogor')

    @patch('api.views.weather_payload')
    def test_weather_unavailable_returns_503(self, payload):
        from smart_care.weather import WeatherUnavailable

        payload.side_effect = WeatherUnavailable('timeout')
        response = self.client.get('/api/weather/')
        self.assertEqual(response.status_code, 503)


class JournalApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user('rina', password='rahasia123')
        self.other = User.objects.create_user('budi', password='rahasia123')
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        self.patch_obj = EcoPatch.objects.create(
            owner=self.user, name='Balkon', space_type='balcony', city='Depok'
        )

    def test_create_journal_fills_user_and_patch_name(self):
        response = self.client.post(
            '/api/journals/',
            {
                'ecopatch': self.patch_obj.pk,
                'plant_name': 'Cabai',
                'date': '2026-11-18',
                'title': 'Daun baru',
                'notes': 'Tumbuh subur',
                'plant_condition': 'healthy',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['ecopatch_name'], 'Balkon')
        self.assertEqual(GardenJournal.objects.get().user, self.user)

    def test_other_users_journals_are_hidden(self):
        GardenJournal.objects.create(
            user=self.other, plant_name='Tomat', date='2026-11-18', title='Punya Budi', notes='-'
        )
        response = self.client.get('/api/journals/')
        self.assertEqual(response.data['count'], 0)

    def test_books_group_by_plant(self):
        for day in ('2026-11-17', '2026-11-18'):
            GardenJournal.objects.create(
                user=self.user, plant_name='Cabai', date=day, title=f'Catatan {day}', notes='-'
            )
        response = self.client.get('/api/journals/books/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['plant_name'], 'Cabai')
        self.assertEqual(response.data[0]['count'], 2)

    def test_negative_height_is_rejected(self):
        response = self.client.post(
            '/api/journals/',
            {'plant_name': 'Cabai', 'date': '2026-11-18', 'title': 'X', 'notes': '-', 'plant_height': -1},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('plant_height', response.data)


class SeedExchangeApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user('rina', password='rahasia123')
        self.requester = User.objects.create_user('budi', password='rahasia123')
        self.owner_token = Token.objects.create(user=self.owner)
        self.requester_token = Token.objects.create(user=self.requester)
        self.listing = SeedExchange.objects.create(
            user=self.owner,
            title='Bibit cabai',
            item_type=SeedExchange.ItemType.SEEDLING,
            city='Depok',
            transaction_type=SeedExchange.TransactionType.GIVEAWAY,
            contact='6281234567890',
        )

    def test_list_is_public_but_contact_is_hidden(self):
        response = self.client.get('/api/seeds/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['owner_contact'], '')

    def test_contact_visible_after_login(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        response = self.client.get('/api/seeds/')
        self.assertEqual(response.data['results'][0]['owner_contact'], '6281234567890')

    def test_owner_cannot_book_own_listing(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        response = self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        self.assertEqual(response.status_code, 403)

    def test_booking_flow(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        booked = self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        self.assertEqual(booked.status_code, 200)
        self.assertEqual(booked.data['status'], 'requested')

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        accepted = self.client.post(f'/api/seeds/{self.listing.pk}/accept/')
        self.assertEqual(accepted.data['status'], 'reserved')

        completed = self.client.post(f'/api/seeds/{self.listing.pk}/complete/')
        self.assertEqual(completed.data['status'], 'completed')

    def test_non_owner_cannot_accept(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        response = self.client.post(f'/api/seeds/{self.listing.pk}/accept/')
        self.assertEqual(response.status_code, 404)

    def test_non_owner_cannot_delete(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        response = self.client.delete(f'/api/seeds/{self.listing.pk}/')
        self.assertEqual(response.status_code, 403)
