from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import Conference
from apps.users.models import Role, RoleName

User = get_user_model()


class ConferenceConfigurationApiTests(APITestCase):
    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.admin = User.objects.create_user(
            email="conference.admin@example.test",
            password="Password123!",
            full_name="Admin de conferencia",
            affiliation="Universidad QA",
            roles=[RoleName.ADMIN],
        )
        self.committee = User.objects.create_user(
            email="conference.committee@example.test",
            password="Password123!",
            full_name="Comité de conferencia",
            affiliation="Universidad QA",
            roles=[RoleName.COMITE],
        )
        self.author = User.objects.create_user(
            email="conference.author@example.test",
            password="Password123!",
            full_name="Autor de conferencia",
            affiliation="Universidad QA",
            roles=[RoleName.AUTOR],
        )
        self.url = reverse("conference-configuration")
        self.payload = {
            "edition_name": "Symposia 2027",
            "submission_deadline": "2026-12-30",
            "evaluation_deadline": "2027-01-10",
            "presentation_version_deadline": "2027-01-28",
            "publication_version_deadline": "2027-02-05",
            "event_start_date": "2027-01-25",
            "event_end_date": "2027-01-26",
            "talk_duration_minutes": 45,
        }

    def test_admin_can_create_and_read_conference_configuration(self):
        self.client.force_authenticate(self.admin)

        missing_response = self.client.get(self.url)
        self.assertEqual(missing_response.status_code, status.HTTP_200_OK)
        self.assertEqual(missing_response.data, {"configuration": None})
        self.assertTrue(missing_response.content)

        create_response = self.client.put(self.url, self.payload, format="json")

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Conference.objects.count(), 1)
        self.assertEqual(
            create_response.data["configuration"]["edition_name"],
            self.payload["edition_name"],
        )

        read_response = self.client.get(self.url)
        self.assertEqual(read_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            read_response.data["configuration"]["submission_deadline"],
            self.payload["submission_deadline"],
        )

    def test_admin_updates_existing_conference_instead_of_creating_another(self):
        self.client.force_authenticate(self.admin)
        self.client.put(self.url, self.payload, format="json")
        original_id = Conference.objects.get().id
        updated_payload = {
            **self.payload,
            "edition_name": "Symposia 2028",
            "event_start_date": "2028-01-25",
            "event_end_date": "2028-01-26",
        }

        response = self.client.put(self.url, updated_payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["configuration"]["id"], original_id)
        self.assertEqual(Conference.objects.count(), 1)
        self.assertEqual(
            response.data["configuration"]["edition_name"],
            "Symposia 2028",
        )

    def test_only_admin_can_manage_conference_configuration(self):
        anonymous_response = self.client.get(self.url)
        self.assertEqual(
            anonymous_response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        for user in (self.committee, self.author):
            with self.subTest(role=user.roles.first().name):
                self.client.force_authenticate(user)
                response = self.client.put(self.url, self.payload, format="json")
                self.assertEqual(
                    response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

        self.assertEqual(Conference.objects.count(), 0)

    def test_rejects_event_end_before_event_start(self):
        self.client.force_authenticate(self.admin)
        invalid_payload = {
            **self.payload,
            "event_start_date": "2027-01-26",
            "event_end_date": "2027-01-25",
        }

        response = self.client.put(self.url, invalid_payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("event_end_date", response.data)
        self.assertEqual(Conference.objects.count(), 0)
