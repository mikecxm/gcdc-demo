from typing import Optional

import requests
from django.conf import settings


GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


class OAuthExchangeError(Exception):
    pass


class OAuthProviderUnavailable(OAuthExchangeError):
    pass


def exchange_authorization_code(code: str, redirect_uri: Optional[str] = None) -> dict:
    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    client_secret = getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
    configured_redirect_uri = getattr(settings, "GOOGLE_OAUTH_REDIRECT_URI", "")

    if not client_id or not client_secret:
        raise OAuthProviderUnavailable("OAuth no está configurado en el servidor.")

    if (
        redirect_uri
        and configured_redirect_uri
        and redirect_uri != configured_redirect_uri
    ):
        raise OAuthExchangeError("La URI de redirección OAuth no es válida.")

    payload = {
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": configured_redirect_uri or redirect_uri or "",
        "grant_type": "authorization_code",
    }

    try:
        response = requests.post(GOOGLE_TOKEN_URL, data=payload, timeout=10)
    except requests.RequestException as exc:
        raise OAuthProviderUnavailable(
            "No fue posible contactar al proveedor OAuth."
        ) from exc

    if response.status_code != 200:
        raise OAuthExchangeError("El código OAuth no es válido o expiró.")

    data = response.json()
    if not isinstance(data, dict):
        raise OAuthExchangeError("La respuesta del proveedor OAuth no es válida.")
    access_token = data.get("access_token")
    if not access_token:
        raise OAuthExchangeError("El proveedor OAuth no devolvió un token de acceso.")
    return data


def verify_google_access_token(access_token: str) -> dict:
    expected_audience = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    if not expected_audience:
        raise OAuthProviderUnavailable("OAuth no está configurado en el servidor.")

    try:
        token_response = requests.get(
            GOOGLE_TOKENINFO_URL,
            params={"access_token": access_token},
            timeout=10,
        )
        if token_response.status_code != 200:
            raise OAuthExchangeError("El token OAuth no es válido o expiró.")
        token_info = token_response.json()
        if not isinstance(token_info, dict):
            raise OAuthExchangeError("La respuesta del proveedor OAuth no es válida.")
        audience = (
            token_info.get("issued_to")
            or token_info.get("aud")
            or token_info.get("audience")
        )
        if audience != expected_audience:
            raise OAuthExchangeError(
                "El token OAuth fue emitido para otra aplicación."
            )

        response = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise OAuthProviderUnavailable(
            "No fue posible contactar al proveedor OAuth."
        ) from exc

    if response.status_code != 200:
        raise OAuthExchangeError("El token OAuth no es válido o expiró.")

    profile = response.json()
    if not isinstance(profile, dict):
        raise OAuthExchangeError("La respuesta del proveedor OAuth no es válida.")
    if profile.get("email_verified") is not True:
        raise OAuthExchangeError("El correo electrónico OAuth no está verificado.")
    return profile

def verify_google_id_token(id_token: str) -> dict:
    expected_audience = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    if not expected_audience:
        raise OAuthProviderUnavailable("OAuth no está configurado en el servidor.")

    try:
        response = requests.get(
            GOOGLE_TOKENINFO_URL,
            params={"id_token": id_token},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise OAuthProviderUnavailable(
            "No fue posible contactar al proveedor OAuth."
        ) from exc

    if response.status_code != 200:
        raise OAuthExchangeError("El token OAuth no es válido o expiró.")

    profile = response.json()
    if not isinstance(profile, dict):
        raise OAuthExchangeError("La respuesta del proveedor OAuth no es válida.")
    audience = profile.get("aud")
    audience_matches = (
        expected_audience in audience
        if isinstance(audience, list)
        else audience == expected_audience
    )
    if not audience_matches:
        raise OAuthExchangeError("El token OAuth fue emitido para otra aplicación.")
    if str(profile.get("email_verified", "")).lower() not in {"true", "1"}:
        raise OAuthExchangeError("El correo electrónico OAuth no está verificado.")
    return profile
