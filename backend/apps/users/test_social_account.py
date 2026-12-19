from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.users.models import CustomUser, SocialAccount


class SocialAccountTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            email="social.user@univalle.edu.co",
            password="ClaveSegura123*",
            full_name="Usuario Social",
            affiliation="Univalle",
        )

    def test_persists_provider_id_and_user_foreign_key(self):
        account = SocialAccount.objects.create(
            provider_id="google-subject-123",
            user=self.user,
        )

        self.assertEqual(account.provider_id, "google-subject-123")
        self.assertEqual(account.user_id, self.user.pk)
        self.assertEqual(account.user, self.user)
        self.assertEqual(self.user.social_accounts.get(), account)

    def test_provider_id_is_unique_across_accounts(self):
        SocialAccount.objects.create(
            provider_id="google-subject-123",
            user=self.user,
        )
        another_user = CustomUser.objects.create_user(
            email="another.social.user@univalle.edu.co",
            password="ClaveSegura123*",
            full_name="Otro Usuario",
            affiliation="Univalle",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            SocialAccount.objects.create(
                provider_id="google-subject-123",
                user=another_user,
            )

    def test_deleting_user_cascades_to_social_accounts(self):
        account = SocialAccount.objects.create(
            provider_id="google-subject-123",
            user=self.user,
        )
        account_id = account.pk

        self.user.delete()

        self.assertFalse(SocialAccount.objects.filter(pk=account_id).exists())
