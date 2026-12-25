from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse, NoReverseMatch
from rest_framework.test import APIClient

from apps.users.models import CustomUser, RoleName, SocialAccount


class OAuthIntegrationSecurityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.oauth_url = self._get_oauth_url()

    def _get_oauth_url(self):
        for name in ("oauth-exchange", "google-oauth-exchange"):
            try:
                return reverse(name)
            except NoReverseMatch:
                continue
        return "/api/v1/auth/oauth/exchange/"

    def test_oauth_exchange_endpoint_resolves(self):
        self.assertTrue(self.oauth_url.startswith("/"))
        response = self.client.post(self.oauth_url, {}, format="json")
        self.assertIn(response.status_code, (400, 401, 503))

    def test_reject_invalid_authorization_code_without_creating_user(self):
        from apps.users.services.oauth import OAuthExchangeError

        initial_users = CustomUser.objects.count()
        initial_accounts = SocialAccount.objects.count()

        with patch(
            "apps.users.services.oauth.exchange_authorization_code",
            side_effect=OAuthExchangeError("Código inválido"),
        ):
            response = self.client.post(
                self.oauth_url,
                {"code": "codigo-invalido", "provider": "google"},
                format="json",
            )

        self.assertIn(response.status_code, (400, 401, 503))
        self.assertEqual(CustomUser.objects.count(), initial_users)
        self.assertEqual(SocialAccount.objects.count(), initial_accounts)

    def test_provider_unavailable_returns_service_error(self):
        from apps.users.services.oauth import OAuthProviderUnavailable

        initial_users = CustomUser.objects.count()

        with patch(
            "apps.users.services.oauth.exchange_authorization_code",
            side_effect=OAuthProviderUnavailable("Proveedor no disponible"),
        ):
            response = self.client.post(
                self.oauth_url,
                {"code": "codigo-valido", "provider": "google"},
                format="json",
            )

        self.assertIn(response.status_code, (400, 502, 503))
        self.assertEqual(CustomUser.objects.count(), initial_users)

    def test_reject_unverified_email_claims_if_service_exposes_profile(self):
        initial_users = CustomUser.objects.count()
        mock_payload = {
            "access_token": "mock-access-token",
            "id_token_claims": {
                "sub": "google-sub-unverified",
                "email": "victima@example.com",
                "email_verified": False,
            },
        }

        with patch(
            "apps.users.services.oauth.exchange_authorization_code",
            return_value=mock_payload,
        ):
            response = self.client.post(
                self.oauth_url,
                {"code": "codigo-sin-verificacion", "provider": "google"},
                format="json",
            )

        if response.status_code in (200, 201):
            self.fail(
                "El intercambio OAuth aceptó un payload con email_verified=False; "
                "revisar validación anti-suplantación en OAuthExchangeView."
            )
        self.assertEqual(CustomUser.objects.count(), initial_users)

    def test_existing_user_collision_does_not_escalate_roles(self):
        existing_user = CustomUser.objects.create_user(
            email="autor@example.com",
            password="PasswordSeguro123!",
            full_name="Autor Existente",
        )
        initial_roles = set(existing_user.roles.values_list("name", flat=True))

        with patch(
            "apps.users.services.oauth.exchange_authorization_code",
            return_value={"access_token": "mock-access-token"},
        ):
            self.client.post(
                self.oauth_url,
                {
                    "code": "codigo-colision",
                    "provider": "google",
                    "role": RoleName.ADMIN,
                },
                format="json",
            )

        existing_user.refresh_from_db()
        after_roles = set(existing_user.roles.values_list("name", flat=True))
        self.assertEqual(initial_roles, after_roles)
        self.assertNotIn(RoleName.ADMIN, after_roles)
