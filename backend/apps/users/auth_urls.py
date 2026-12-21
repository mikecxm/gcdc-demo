from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    LoginView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
    OAuthExchangeView,
)

urlpatterns = [
    path("login/", LoginView.as_view(), name="auth-login"),
    path("oauth/exchange/", OAuthExchangeView.as_view(), name="oauth-exchange"),
    path("google/", OAuthExchangeView.as_view(), name="google-oauth-exchange"),
    path("refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path(
        "password-reset/request/",
        PasswordResetRequestView.as_view(),
        name="password-reset-request",
    ),
    path(
        "password-reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
]