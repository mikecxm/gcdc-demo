from django.urls import path

from .views import ConferenceConfigurationView, ThematicLineListView

# Rutas para el módulo conferences (ediciones de conferencias, líneas temáticas)
urlpatterns = [
    path(
        "configuration/",
        ConferenceConfigurationView.as_view(),
        name="conference-configuration",
    ),
    path("thematic-lines/", ThematicLineListView.as_view(), name="thematic-lines"),
]