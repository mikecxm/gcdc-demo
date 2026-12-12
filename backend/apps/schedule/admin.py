from django.contrib import admin

from .models import Agenda, AgendaSesion, ConferenciaConfig, Sala

admin.site.register(Agenda)
admin.site.register(ConferenciaConfig)
admin.site.register(Sala)
admin.site.register(AgendaSesion)
