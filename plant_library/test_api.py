from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from my_ecopatch.models import EcoPatch
from plant_library.models import Plant

User = get_user_model()


class PlantLibraryApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='nurul', password='Password123!')
        self.other_user = User.objects.create_user(username='haikal', password='Password123!')
        self.admin = User.objects.create_user(
            username='admin_nurul',
            password='Password123!',
            is_staff=True,
        )

        self.bayam = Plant.objects.create(
            name='Bayam Hijau',
            scientific_name='Amaranthus tricolor',
            category=Plant.Category.VEGETABLES,
            sunlight=Plant.Sunlight.FULL,
            watering=Plant.Watering.HIGH,
            difficulty=Plant.Difficulty.EASY,
            indoor_outdoor=Plant.Placement.OUTDOOR,
            space_requirement=Plant.SpaceRequirement.BALCONY,
            description='Cepat panen.',
        )
        self.monstera = Plant.objects.create(
            name='Monstera',
            scientific_name='Monstera deliciosa',
            category=Plant.Category.INDOOR_LOW_LIGHT,
            sunlight=Plant.Sunlight.SHADE,
            watering=Plant.Watering.LOW,
            difficulty=Plant.Difficulty.EASY,
            indoor_outdoor=Plant.Placement.INDOOR,
            space_requirement=Plant.SpaceRequirement.INDOOR,
            description='Cocok dalam ruangan.',
        )

        self.patch = EcoPatch.objects.create(
            owner=self.user,
            name='Balkon Kos',
            space_type='balcony',
            sunlight='full',
            city='Depok',
        )
        self.other_patch = EcoPatch.objects.create(
            owner=self.other_user,
            name='Teras Haikal',
            space_type='terrace',
            sunlight='partial',
            city='Jakarta',
        )

    def test_guest_can_list_and_filter_plants(self):
        res = self.client.get('/api/plants/', {'sunlight': 'full', 'space_requirement': 'balcony'})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['count'], 1)
        self.assertEqual(res.data['results'][0]['name'], 'Bayam Hijau')
        self.assertEqual(res.data['results'][0]['space_requirement_display'], 'Balkon')

    def test_guest_can_retrieve_plant_detail(self):
        res = self.client.get(f'/api/plants/{self.bayam.pk}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['name'], 'Bayam Hijau')

    def test_recommendations_requires_auth_and_filters_owner(self):
        unauth = self.client.get(f'/api/plants/recommendations/?patch={self.patch.pk}')
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.user)
        forbidden_other = self.client.get(f'/api/plants/recommendations/?patch={self.other_patch.pk}')
        self.assertEqual(forbidden_other.status_code, status.HTTP_404_NOT_FOUND)

        ok = self.client.get(f'/api/plants/recommendations/?patch={self.patch.pk}')
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        names = [item['name'] for item in ok.data]
        self.assertEqual(names, ['Bayam Hijau'])
        self.assertIn('reason', ok.data[0])

    def test_only_admin_can_create_update_delete_plants(self):
        payload = {
            'name': 'Kemangi',
            'scientific_name': 'Ocimum basilicum',
            'category': 'herbs',
            'sunlight': 'full',
            'watering': 'moderate',
            'difficulty': 'easy',
            'indoor_outdoor': 'both',
            'space_requirement': 'balcony',
            'description': 'Aromatik.',
        }

        # Guest -> 401
        self.assertEqual(
            self.client.post('/api/plants/', payload, format='json').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Non-staff user -> 403
        self.client.force_authenticate(user=self.user)
        self.assertEqual(
            self.client.post('/api/plants/', payload, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Admin -> 201, 200, 204
        self.client.force_authenticate(user=self.admin)
        created = self.client.post('/api/plants/', payload, format='json')
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        plant_id = created.data['id']

        updated = self.client.patch(
            f'/api/plants/{plant_id}/',
            {'name': 'Kemangi Segar'},
            format='json',
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(updated.data['name'], 'Kemangi Segar')

        deleted = self.client.delete(f'/api/plants/{plant_id}/')
        self.assertEqual(deleted.status_code, status.HTTP_204_NO_CONTENT)
