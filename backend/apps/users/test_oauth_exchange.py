from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.users.models import CustomUser, RoleName
from apps.users.services.oauth import OAuthExchangeError, OAuthProviderUnavailable
from apps.users.services import oauth


OAUTH_URL = "/api/v1/auth/oauth/exchange/"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OAuthExchangeTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch(
        "apps.users.views.verify_google_access_token",
        return_value={
            "email": "oauth.user@univalle.edu.co",
            "email_verified": True,
            "name": "Usuario OAuth",
            "sub": "google-user-1",
        },
    )
    def test_crea_usuario_autor_y_devuelve_jwt(self, verify_profile):
        response = self.client.post(
            OAUTH_URL,
            {"provider": "google", "access_token": "token-valido"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["created"])
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["roles"], [RoleName.AUTOR])
        self.assertEqual(response.data["active_role"], RoleName.AUTOR)

        user = CustomUser.all_objects.get(email="oauth.user@univalle.edu.co")
        self.assertEqual(user.full_name, "Usuario OAuth")
        self.assertFalse(user.has_usable_password())
        self.assertTrue(user.has_role(RoleName.AUTOR))
        verify_profile.assert_called_once_with("token-valido")

    @patch(
        "apps.users.views.verify_google_access_token",
        return_value={
            "email": "oauth.user@univalle.edu.co",
            "email_verified": True,
            "name": "Usuario OAuth",
        },
    )
    def test_reutiliza_usuario_existente_sin_crearlo_de_nuevo(self, verify_profile):
        CustomUser.objects.create_user(
            email="oauth.user@univalle.edu.co",
            password="ClaveSegura123*",
            full_name="Usuario Existente",
            affiliation="Univalle",
        )

        response = self.client.post(
            OAUTH_URL,
            {"access_token": "token-valido"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["created"])
        self.assertEqual(
            CustomUser.all_objects.filter(email="oauth.user@univalle.edu.co").count(),
            1,
        )

    @patch(
        "apps.users.views.exchange_authorization_code",
        return_value={"access_token": "token-intercambiado"},
    )
    @patch(
        "apps.users.views.verify_google_access_token",
        return_value={
            "email": "oauth.code@univalle.edu.co",
            "email_verified": True,
            "name": "Usuario con código",
        },
    )
    def test_intercambia_codigo_de_autorizacion(
        self, verify_profile, exchange_code
    ):
        response = self.client.post(
            OAUTH_URL,
            {
                "provider": "google",
                "code": "codigo-autorizacion",
                "redirect_uri": "http://localhost:5173/",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["created"])
        exchange_code.assert_called_once_with(
            "codigo-autorizacion", "http://localhost:5173/"
        )
        verify_profile.assert_called_once_with("token-intercambiado")

    @patch(
        "apps.users.views.verify_google_id_token",
        return_value={
            "email": "oauth.id@univalle.edu.co",
            "email_verified": "true",
            "name": "Usuario ID",
        },
    )
    def test_acepta_id_token_verificado(self, verify_profile):
        response = self.client.post(
            OAUTH_URL,
            {"id_token": "id-token-valido"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["created"])
        verify_profile.assert_called_once_with("id-token-valido")

    @patch(
        "apps.users.views.verify_google_access_token",
        side_effect=OAuthExchangeError("El token OAuth no es válido o expiró."),
    )
    def test_token_invalido_no_crea_usuario(self, verify_profile):
        response = self.client.post(
            OAUTH_URL,
            {"access_token": "token-invalido"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("access", response.data)
        self.assertEqual(CustomUser.all_objects.count(), 0)

    def test_solicitud_sin_token_retorna_400(self):
        response = self.client.post(OAUTH_URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_rechaza_proveedor_no_soportado(self):
        response = self.client.post(
            OAUTH_URL,
            {"provider": "otro", "access_token": "token"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(CustomUser.all_objects.count(), 0)

    @patch(
        "apps.users.views.verify_google_access_token",
        side_effect=OAuthProviderUnavailable(
            "No fue posible contactar al proveedor OAuth."
        ),
    )
    def test_error_de_disponibilidad_del_proveedor_retorna_503(self, verify_profile):
        response = self.client.post(
            OAUTH_URL,
            {"access_token": "token-valido"},
            format="json",
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(CustomUser.all_objects.count(), 0)

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="cliente-esperado")
    @patch("apps.users.services.oauth.requests.get")
    def test_token_de_acceso_debe_pertenecer_a_esta_aplicacion(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"issued_to": "otro-cliente"}

        with self.assertRaises(OAuthExchangeError):
            oauth.verify_google_access_token("token-de-otra-aplicacion")

        get.assert_called_once()
