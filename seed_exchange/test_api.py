"""Uji endpoint Seed Exchange untuk aplikasi mobile (`/api/seeds/`)."""

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from seed_exchange.models import SeedExchange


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

    def test_owner_and_requester_flags(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        own = self.client.get('/api/seeds/').data['results'][0]
        self.assertTrue(own['is_owner'])
        self.assertFalse(own['is_requester'])

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        booked = self.client.get('/api/seeds/').data['results'][0]
        self.assertFalse(booked['is_owner'])
        self.assertTrue(booked['is_requester'])

    def test_mine_filters_own_listings(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        response = self.client.get('/api/seeds/?mine=true')
        self.assertEqual(response.data['count'], 0)

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        response = self.client.get('/api/seeds/?mine=true')
        self.assertEqual(response.data['count'], 1)

    def test_search_and_status_filter(self):
        SeedExchange.objects.create(
            user=self.owner,
            title='Stek rosemary',
            item_type=SeedExchange.ItemType.CUTTING,
            city='Bandung',
            transaction_type=SeedExchange.TransactionType.SWAP,
            contact='6281234567890',
        )
        response = self.client.get('/api/seeds/?search=rosemary')
        self.assertEqual(response.data['count'], 1)
        response = self.client.get('/api/seeds/?city=Depok&status=available')
        self.assertEqual(response.data['count'], 1)

    def test_owner_cannot_book_own_listing(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        response = self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        self.assertEqual(response.status_code, 403)

    def test_guest_cannot_book(self):
        response = self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        self.assertEqual(response.status_code, 401)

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

    def test_requester_can_cancel_booking(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        cancelled = self.client.post(f'/api/seeds/{self.listing.pk}/cancel/')
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data['status'], 'available')

    def test_owner_can_reopen_listing(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        self.client.post(f'/api/seeds/{self.listing.pk}/book/')

        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        reopened = self.client.post(f'/api/seeds/{self.listing.pk}/reopen/')
        self.assertEqual(reopened.data['status'], 'available')

    def test_non_owner_cannot_accept(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        self.client.post(f'/api/seeds/{self.listing.pk}/book/')
        response = self.client.post(f'/api/seeds/{self.listing.pk}/accept/')
        self.assertEqual(response.status_code, 404)

    def test_non_owner_cannot_delete(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.requester_token.key}')
        response = self.client.delete(f'/api/seeds/{self.listing.pk}/')
        self.assertEqual(response.status_code, 403)

    def test_create_listing_sets_owner_and_contact_copy(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.owner_token.key}')
        response = self.client.post(
            '/api/seeds/',
            {
                'title': 'Biji mint',
                'item_type': 'seed',
                'plant_name': 'Mint',
                'city': 'Depok',
                'transaction_type': 'swap',
                'description': 'Siap tanam.',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['owner'], 'rina')
        self.assertTrue(response.data['is_owner'])
