"""Fondasi REST API: batas permintaan dan bentuk error yang seragam."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.exceptions import Throttled
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from main.api.exceptions import api_exception_handler

User = get_user_model()


class ApiThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_anonymous_clients_are_limited_per_address(self):
        rates = {**SimpleRateThrottle.THROTTLE_RATES, 'anon': '3/min'}
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, rates):
            client = APIClient()
            codes = [client.get(reverse('api_plant-list')).status_code for _ in range(5)]
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertEqual(codes[3:], [429, 429])

    def test_throttled_response_is_json_with_retry_after(self):
        rates = {**SimpleRateThrottle.THROTTLE_RATES, 'anon': '1/min'}
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, rates):
            client = APIClient()
            client.get(reverse('api_plant-list'))
            response = client.get(reverse('api_plant-list'))
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response['Content-Type'], 'application/json')
        self.assertIn('Terlalu banyak permintaan', response.data['detail'])
        self.assertGreater(response.data['retry_after'], 0)
        self.assertEqual(response['Retry-After'], str(response.data['retry_after']))

    def test_normal_use_is_not_limited(self):
        client = APIClient()
        codes = {client.get(reverse('api_plant-list')).status_code for _ in range(20)}
        self.assertEqual(codes, {200})


class ApiErrorShapeTests(TestCase):
    def test_unexpected_error_is_json_500_and_hides_the_details(self):
        user = User.objects.create_user('salwa', 's@example.com', 'rahasia-Kuat-1')
        client = APIClient()
        client.force_authenticate(user)
        with mock.patch('main.api.views.user_payload', side_effect=RuntimeError('rahasia internal')):
            with self.assertLogs('ecopatch.api', level='ERROR'):
                response = client.get(reverse('api_me'))
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response['Content-Type'], 'application/json')
        self.assertNotIn('rahasia internal', str(response.data))
        self.assertIn('detail', response.data)

    def test_missing_token_is_a_json_401(self):
        response = APIClient().get(reverse('api_me'))
        self.assertEqual(response.status_code, 401)
        self.assertIn('detail', response.data)

    def test_unknown_api_object_is_a_json_404(self):
        user = User.objects.create_user('salwa', 's@example.com', 'rahasia-Kuat-1')
        client = APIClient()
        client.force_authenticate(user)
        response = client.get(reverse('api_plant-detail', args=[999999]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response['Content-Type'], 'application/json')

    def test_handler_rounds_retry_after_up(self):
        response = api_exception_handler(Throttled(wait=29.2), {'view': None, 'request': None})
        self.assertEqual(response.data['retry_after'], 30)
