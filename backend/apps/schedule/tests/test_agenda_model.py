from django.test import TestCase
from django.utils import timezone

from apps.schedule.models import Agenda


class AgendaPublicationFieldsTests(TestCase):
    def test_publication_fields_default_and_persist(self):
        agenda = Agenda.objects.create()

        self.assertFalse(agenda.is_published)
        self.assertIsNone(agenda.published_at)
        self.assertEqual(agenda.version, 1)

        published_at = timezone.now()
        agenda.is_published = True
        agenda.published_at = published_at
        agenda.version = 2
        agenda.save()
        agenda.refresh_from_db()

        self.assertTrue(agenda.is_published)
        self.assertEqual(agenda.published_at, published_at)
        self.assertEqual(agenda.version, 2)
