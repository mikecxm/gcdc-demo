"""Seed the disposable SQLite database used only by the HU-18 load test."""
import os
from datetime import date, time, timedelta
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_loadtest")

import django

django.setup()

from django.conf import settings
from django.core.management import call_command
from django.contrib.auth import get_user_model

from apps.conferences.models import Article, ArticleStatus, ThematicLine
from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala


EXPECTED_DATABASE = (
    Path(settings.BASE_DIR) / "qa-results" / "hu18" / "load-test.sqlite3"
).resolve()
configured_database = Path(settings.DATABASES["default"]["NAME"]).resolve()
if configured_database != EXPECTED_DATABASE:
    raise RuntimeError(
        "Refusing to seed: HU-18 load QA must use its dedicated SQLite database."
    )

call_command("migrate", interactive=False, verbosity=0)
call_command("flush", interactive=False, verbosity=0)

User = get_user_model()
author = User.objects.create_user(
    email="hu18-load-qa@example.test",
    password="LoadOnly-Password123!",
    full_name="Autor de carga HU18",
    affiliation="Universidad QA",
)
lines = [
    ThematicLine.objects.create(name=f"HU18 QA Línea {index + 1}")
    for index in range(5)
]

start_date = date(2026, 12, 21)
config = ConferenciaConfig.objects.create(
    fecha_inicio_evento_lunes=start_date,
    fecha_fin_evento_viernes=start_date + timedelta(days=4),
    duracion_ponencia_minutos=45,
    hora_inicio_jornada=time(8, 0),
    hora_fin_jornada=time(18, 0),
    hora_inicio_almuerzo=time(12, 0),
    hora_fin_almuerzo=time(14, 0),
)
rooms = [
    Sala.objects.create(
        id_conferencia=config,
        nombre_sala=f"Sala QA {index + 1}",
        capacidad=100,
    )
    for index in range(5)
]

session_count = 0
for day_index in range(5):
    day = start_date + timedelta(days=day_index)
    for room_index, room in enumerate(rooms):
        for slot_index in range(4):
            article = Article.objects.create(
                title=f"HU18 QA Ponencia {session_count + 1:03}",
                abstract="Artículo sintético para medir la consulta pública de agenda.",
                keywords="QA,agenda,performance",
                thematic_line=lines[(room_index + slot_index) % len(lines)],
                responsible_author=author,
                status=ArticleStatus.AVAL_PRESENTACION,
                is_enabled=True,
            )
            start_hour = 8 + slot_index
            AgendaSesion.objects.create(
                articulo=article,
                sala=room,
                dia_semana=day,
                hora_inicio=time(start_hour, 0),
                hora_fin=time(start_hour, 45),
                agenda_publicada=True,
            )
            session_count += 1

print(f"Seeded {session_count} published sessions across 5 days and 5 rooms.")
