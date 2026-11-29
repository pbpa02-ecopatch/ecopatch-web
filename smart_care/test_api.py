"""Tests untuk REST API Smart Care (`/api/care-tasks/` dan `/api/weather/`). Tidak menyentuh jaringan."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from .models import CareTask
from .test_care import FAST_HASHER, make_patch, make_patch_plant, make_task
from .weather import WeatherUnavailable

LIST_URL = "/api/care-tasks/"
WEATHER_URL = "/api/weather/"
WEATHER = {"available": True, "city": "Depok", "temperature": 29, "daily": []}


def detail(pk, suffix=""):
    return f"{LIST_URL}{pk}/{suffix}"


@FAST_HASHER
class ApiTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("salwa", password="pw12345678")
        self.other = User.objects.create_user("budi", password="pw12345678")
        self.api = self.client_for(self.user)

    def client_for(self, user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")
        return client

    def plant(self, name="Cabai", user=None, **kwargs):
        return make_patch_plant(user or self.user, name, **kwargs)

    def post(self, plant, **overrides):
        body = {"patch_plant": plant.pk, "task_type": "watering", "due_date": timezone.localdate().isoformat()}
        body.update(overrides)
        return self.api.post(LIST_URL, body, format="json")


class AuthTests(ApiTestCase):
    def test_every_endpoint_needs_a_token(self):
        task = make_task(self.user)
        guest = APIClient()
        for method, url in [
            ("get", LIST_URL), ("post", LIST_URL), ("get", detail(task.pk)), ("patch", detail(task.pk)),
            ("delete", detail(task.pk)), ("post", detail(task.pk, "complete/")), ("post", detail(task.pk, "undo/")),
            ("get", LIST_URL + "plants/"), ("get", WEATHER_URL),
        ]:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(guest, method)(url).status_code, 401)

    def test_browser_session_does_not_count_as_login(self):
        # web memakai sesi, mobile memakai token: cookie sesi tidak boleh membuka /api/
        client = APIClient()
        client.login(username="salwa", password="pw12345678")
        self.assertEqual(client.get(LIST_URL).status_code, 401)


class ListTests(ApiTestCase):
    def test_list_only_returns_own_tasks_with_pagination_shape(self):
        mine = make_task(self.user, plant_name="Cabai")
        make_task(self.other, plant_name="Rahasia")

        response = self.api.get(LIST_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"count", "next", "previous", "results"})
        self.assertEqual([row["id"] for row in response.data["results"]], [mine.pk])

    def test_row_has_the_fields_the_app_reads(self):
        make_task(self.user, due_date=timezone.localdate() - timedelta(days=2))

        row = self.api.get(LIST_URL).data["results"][0]

        self.assertEqual(row["plant_name"], "Cabai")
        self.assertEqual(row["task_type"], "watering")
        self.assertEqual(row["task_type_display"], "Penyiraman")
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["status_display"], "Belum selesai")
        self.assertEqual(row["source"], "manual")
        self.assertTrue(row["is_overdue"])
        self.assertTrue(row["is_outdoor"])

    def test_skipped_tasks_are_hidden(self):
        make_task(self.user, status=CareTask.Status.SKIPPED)
        self.assertEqual(self.api.get(LIST_URL).data["count"], 0)

    def test_filter_by_date(self):
        today = timezone.localdate()
        make_task(self.user, due_date=today)
        later = make_task(self.user, due_date=today + timedelta(days=3))

        response = self.api.get(LIST_URL, {"date": (today + timedelta(days=3)).isoformat()})

        self.assertEqual([row["id"] for row in response.data["results"]], [later.pk])

    def test_filter_by_completed(self):
        pending = make_task(self.user)
        done = make_task(self.user)
        done.set_status(CareTask.Status.COMPLETED)

        yes = self.api.get(LIST_URL, {"completed": "true"}).data["results"]
        no = self.api.get(LIST_URL, {"completed": "false"}).data["results"]

        self.assertEqual([row["id"] for row in yes], [done.pk])
        self.assertEqual([row["id"] for row in no], [pending.pk])

    def test_bad_filters_are_400_not_500(self):
        self.assertEqual(self.api.get(LIST_URL, {"date": "kemarin"}).status_code, 400)
        self.assertEqual(self.api.get(LIST_URL, {"completed": "mungkin"}).status_code, 400)

    def test_other_users_task_is_404_everywhere(self):
        theirs = make_task(self.other)
        for method, url in [
            ("get", detail(theirs.pk)), ("patch", detail(theirs.pk)), ("delete", detail(theirs.pk)),
            ("post", detail(theirs.pk, "complete/")), ("post", detail(theirs.pk, "undo/")),
        ]:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.api, method)(url).status_code, 404)
        theirs.refresh_from_db()
        self.assertEqual(theirs.status, CareTask.Status.PENDING)


class CreateTests(ApiTestCase):
    def test_create_copies_name_and_outdoor_flag_from_the_plant(self):
        indoor = self.plant("Mint", patch=make_patch(self.user, space_type="indoor"))

        response = self.post(indoor, notes="  pupuk cair ")

        self.assertEqual(response.status_code, 201)
        task = CareTask.objects.get()
        self.assertEqual((task.user, task.patch_plant, task.plant_name), (self.user, indoor, "Mint"))
        self.assertFalse(task.is_outdoor)
        self.assertEqual(task.source, CareTask.Source.MANUAL)
        self.assertEqual(response.data["plant_name"], "Mint")

    def test_forged_server_fields_are_ignored(self):
        plant = self.plant()

        response = self.post(
            plant, plant_name="Palsu", is_outdoor=False, status="completed", source="suggested", user=self.other.pk,
        )

        self.assertEqual(response.status_code, 201)
        task = CareTask.objects.get()
        self.assertEqual(task.user, self.user)
        self.assertEqual(task.plant_name, "Cabai")
        self.assertTrue(task.is_outdoor)
        self.assertEqual((task.status, task.source), (CareTask.Status.PENDING, CareTask.Source.MANUAL))

    def test_plant_is_required(self):
        response = self.api.post(LIST_URL, {"task_type": "watering", "due_date": timezone.localdate().isoformat()},
                                 format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["patch_plant"][0], "Pilih tanamannya dulu.")

    def test_other_users_plant_is_rejected(self):
        theirs = self.plant("Rahasia", user=self.other)
        response = self.post(theirs)
        self.assertEqual(response.status_code, 400)
        self.assertIn("patch_plant", response.data)
        self.assertEqual(CareTask.objects.count(), 0)

    def test_plant_that_is_not_planted_yet_is_rejected(self):
        seed = self.plant("Bibit", status="planned")
        self.assertEqual(self.post(seed).status_code, 400)

    def test_invalid_type_and_missing_date(self):
        plant = self.plant()
        bad_type = self.post(plant, task_type="terbang")
        no_date = self.api.post(LIST_URL, {"patch_plant": plant.pk, "task_type": "watering"}, format="json")
        self.assertEqual(bad_type.status_code, 400)
        self.assertIn("task_type", bad_type.data)
        self.assertEqual(no_date.status_code, 400)
        self.assertIn("due_date", no_date.data)

    def test_date_must_be_within_30_days(self):
        plant = self.plant()
        far = (timezone.localdate() + timedelta(days=31)).isoformat()
        near = (timezone.localdate() + timedelta(days=30)).isoformat()
        self.assertEqual(self.post(plant, due_date=far).status_code, 400)
        self.assertEqual(self.post(plant, due_date=near).status_code, 201)

    def test_notes_are_limited_to_500_characters(self):
        plant = self.plant()
        self.assertEqual(self.post(plant, notes="x" * 501).status_code, 400)
        self.assertEqual(self.post(plant, notes="x" * 500).status_code, 201)


class UpdateAndDeleteTests(ApiTestCase):
    def test_patch_changes_fields_and_keeps_the_plant(self):
        plant = self.plant()
        task = make_task(self.user, patch_plant=plant, plant_name="Cabai")

        response = self.api.patch(detail(task.pk), {"task_type": "pruning", "notes": "ranting kering"}, format="json")

        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual((task.task_type, task.notes, task.patch_plant), ("pruning", "ranting kering", plant))

    def test_changing_the_plant_relinks_name_and_flag(self):
        old = self.plant("Cabai")
        new = self.plant("Mint", patch=make_patch(self.user, "Kamar", space_type="indoor"))
        task = make_task(self.user, patch_plant=old, plant_name="Cabai")

        self.api.patch(detail(task.pk), {"patch_plant": new.pk}, format="json")

        task.refresh_from_db()
        self.assertEqual((task.patch_plant, task.plant_name, task.is_outdoor), (new, "Mint", False))

    def test_cannot_move_a_task_to_another_users_plant(self):
        task = make_task(self.user, patch_plant=self.plant())
        response = self.api.patch(detail(task.pk), {"patch_plant": self.plant(user=self.other).pk}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_legacy_task_without_plant_can_still_be_edited(self):
        task = make_task(self.user)  # dibuat sebelum Smart Care membaca My EcoPatch: patch_plant NULL
        response = self.api.patch(detail(task.pk), {"notes": "dibetulkan"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_unchanged_old_date_is_still_editable(self):
        old = timezone.localdate() - timedelta(days=90)
        task = make_task(self.user, patch_plant=self.plant(), due_date=old)
        response = self.api.patch(detail(task.pk), {"due_date": old.isoformat(), "notes": "ok"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_status_cannot_be_forged_through_patch(self):
        task = make_task(self.user, patch_plant=self.plant())
        self.api.patch(detail(task.pk), {"status": "completed"}, format="json")
        task.refresh_from_db()
        self.assertEqual(task.status, CareTask.Status.PENDING)

    def test_delete(self):
        task = make_task(self.user)
        self.assertEqual(self.api.delete(detail(task.pk)).status_code, 204)
        self.assertFalse(CareTask.objects.filter(pk=task.pk).exists())


class CompleteTests(ApiTestCase):
    def test_complete_and_undo(self):
        task = make_task(self.user)

        done = self.api.post(detail(task.pk, "complete/"))
        self.assertEqual(done.status_code, 200)
        self.assertEqual((done.data["status"], bool(done.data["completed_at"])), ("completed", True))

        undone = self.api.post(detail(task.pk, "undo/"))
        self.assertEqual((undone.data["status"], undone.data["completed_at"]), ("pending", None))

    def test_complete_is_idempotent(self):
        task = make_task(self.user)
        self.api.post(detail(task.pk, "complete/"))
        stamp = CareTask.objects.get(pk=task.pk).completed_at

        again = self.api.post(detail(task.pk, "complete/"))

        self.assertEqual(again.data["status"], "completed")
        self.assertEqual(CareTask.objects.get(pk=task.pk).completed_at, stamp)

    def test_skipped_task_cannot_be_changed(self):
        task = make_task(self.user, status=CareTask.Status.SKIPPED)
        for action in ("complete/", "undo/"):
            response = self.api.post(detail(task.pk, action))
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.data["detail"], "Tugas ini sudah dilewati.")

    def test_completed_task_is_not_overdue(self):
        task = make_task(self.user, due_date=timezone.localdate() - timedelta(days=3))
        task.set_status(CareTask.Status.COMPLETED)
        self.assertFalse(self.api.get(detail(task.pk)).data["is_overdue"])


class PlantsEndpointTests(ApiTestCase):
    def test_lists_only_own_plants_that_are_being_cared_for(self):
        balcony = self.plant("Cabai", patch=make_patch(self.user, "Balkon"))
        self.plant("Bibit", status="planned")
        self.plant("Rahasia", user=self.other)

        response = self.api.get(LIST_URL + "plants/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data, [{"id": balcony.pk, "name": "Cabai", "place": "Balkon", "is_outdoor": True}]
        )


class WeatherTests(ApiTestCase):
    @patch("smart_care.api.views.weather_payload", return_value=WEATHER)
    def test_returns_the_weather_payload_for_the_profile_city(self, payload):
        response = self.api.get(WEATHER_URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, WEATHER)
        payload.assert_called_once_with("Depok")

    @patch("smart_care.api.views.weather_payload", return_value=WEATHER)
    def test_city_query_only_accepts_supported_cities(self, payload):
        self.api.get(WEATHER_URL, {"city": "Bandung"})
        self.api.get(WEATHER_URL, {"city": "Atlantis"})

        self.assertEqual([call.args[0] for call in payload.call_args_list], ["Bandung", "Depok"])

    @patch("smart_care.api.views.weather_payload", side_effect=WeatherUnavailable("down"))
    def test_open_meteo_failure_is_503(self, _payload):
        response = self.api.get(WEATHER_URL)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["available"], False)
        self.assertEqual(response.data["city"], "Depok")
