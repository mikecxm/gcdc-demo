from django.contrib import admin

from .models import (
    AgendaSesion,
    ConferenciaConfig,
    Sala,
    ScheduleAuditEvent,
)

admin.site.register(ConferenciaConfig)
admin.site.register(Sala)
admin.site.register(AgendaSesion)
admin.site.register(ScheduleAuditEvent)
