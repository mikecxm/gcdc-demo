"""HU-16 QA: auditorías independientes de la agenda guardada en BD."""
from datetime import date, time, datetime, timedelta
from itertools import combinations
from time import perf_counter

import pytest
from django.contrib.auth import get_user_model
from django.db import connection

from apps.conferences.models import Article, ArticleStatus, CoAuthor, ThematicLine
from apps.schedule.models import AgendaSesion
from apps.schedule.services import ScheduleOptimizationEngine


@pytest.fixture(params=[45, 60], ids=["ponencias-45min", "ponencias-60min"])
def agenda(db, request):
    """150 artículos, cinco líneas y salas; autores compartidos entre líneas."""
    lines = [ThematicLine.objects.create(name=f"QA temática {i}") for i in range(5)]
    authors = [get_user_model().objects.create(
        email=f"ponente{i}@qa.test", full_name=f"Ponente {i}"
    ) for i in range(30)]
    articles = []
    for i in range(150):
        article = Article.objects.create(
            title=f"Ponencia QA {i}", abstract="Resumen de prueba de agenda.",
            keywords="agenda, QA", thematic_line=lines[i % 5],
            responsible_author=authors[i % 30], status=ArticleStatus.AVAL_PRESENTACION,
        )
        # Un mismo participante aparece como autor y coautor en distintas líneas.
        CoAuthor.objects.create(
            article=article, full_name="Coautor compartido",
            email=f" PONENTE{(i + 1) % 30}@QA.TEST ", affiliation="Universidad QA",
        )
        articles.append(article)
    for state in ArticleStatus.values:
        if state != ArticleStatus.AVAL_PRESENTACION:
            Article.objects.create(
                title=f"Excluido {state}", abstract="No tiene aval de presentación.",
                keywords="QA", thematic_line=lines[0], responsible_author=authors[0],
                status=state,
            )
    Article.objects.create(
        title="Avalado deshabilitado", abstract="Debe excluirse.", keywords="QA",
        thematic_line=lines[0], responsible_author=authors[0],
        status=ArticleStatus.AVAL_PRESENTACION, is_enabled=False,
    )
    config = dict(
        fecha_inicio_evento_lunes=date(2026, 12, 7),
        fecha_fin_evento_viernes=date(2026, 12, 11),
        duracion_ponencia_minutos=request.param,
        hora_inicio_jornada=time(8), hora_fin_jornada=time(18),
        hora_inicio_almuerzo=time(12), hora_fin_almuerzo=time(14),
        salas=[dict(nombre_sala=f"Sala {i}", capacidad=60) for i in range(5)],
    )
    start = perf_counter()
    result = ScheduleOptimizationEngine.generate(config)
    elapsed = perf_counter() - start
    sessions = list(AgendaSesion.objects.select_related(
        "articulo__responsible_author", "articulo__thematic_line", "sala"
    ).prefetch_related("articulo__coauthors"))
    # Evita que las auditorías pasen vacíamente con una agenda incompleta.
    assert len(sessions) == result["scheduled_count"] == len(articles)
    assert result["unscheduled_count"] == 0
    assert set(s.articulo_id for s in sessions) == {a.pk for a in articles}
    return config, result, sessions, elapsed


def test_no_room_overlaps(agenda):
    _, _, sessions, _ = agenda
    adjacent = 0
    for a, b in combinations(sessions, 2):
        if a.sala_id == b.sala_id and a.dia_semana == b.dia_semana:
            assert a.hora_fin <= b.hora_inicio or b.hora_fin <= a.hora_inicio, (a.pk, b.pk)
            adjacent += a.hora_fin == b.hora_inicio or b.hora_fin == a.hora_inicio
    assert adjacent > 0  # Tocar el extremo de otra sesión es válido.


def test_no_speaker_overlaps(agenda):
    _, _, sessions, _ = agenda
    participants = {}
    for session in sessions:
        participants[session.pk] = {
            session.articulo.responsible_author.email.strip().lower(),
            *(c.email.strip().lower() for c in session.articulo.coauthors.all()),
        }
    shared_pairs = 0
    for a, b in combinations(sessions, 2):
        if a.dia_semana == b.dia_semana and participants[a.pk] & participants[b.pk]:
            shared_pairs += 1
            assert a.hora_fin <= b.hora_inicio or b.hora_fin <= a.hora_inicio, (a.pk, b.pk)
    assert shared_pairs > 0


def test_no_lunch_intersections(agenda):
    config, _, sessions, _ = agenda
    for session in sessions:
        assert (session.hora_fin <= config["hora_inicio_almuerzo"]
                or session.hora_inicio >= config["hora_fin_almuerzo"])
        assert config["hora_inicio_jornada"] <= session.hora_inicio < session.hora_fin <= config["hora_fin_jornada"]
        assert config["fecha_inicio_evento_lunes"] <= session.dia_semana <= config["fecha_fin_evento_viernes"]
        assert session.dia_semana.weekday() < 5
        duration = datetime.combine(session.dia_semana, session.hora_fin) - datetime.combine(session.dia_semana, session.hora_inicio)
        assert duration == timedelta(minutes=config["duracion_ponencia_minutos"])


def test_only_enabled_presentation_approved_articles(agenda):
    _, _, sessions, _ = agenda
    for session in sessions:
        assert session.articulo.status == ArticleStatus.AVAL_PRESENTACION
        assert session.articulo.is_enabled


def test_thematic_distribution(agenda):
    _, result, sessions, _ = agenda
    counts = {}
    rooms_by_line = {}
    for session in sessions:
        name = session.articulo.thematic_line.name
        counts[name] = counts.get(name, 0) + 1
        rooms_by_line.setdefault(name, set()).add(session.sala_id)
    assert len(counts) == 5
    assert all(count == 30 for count in counts.values())
    # Hay capacidad suficiente para conservar una sala preferida por línea.
    assert all(len(rooms) == 1 for rooms in rooms_by_line.values())
    assert len(set.union(*rooms_by_line.values())) == 5
    summary = {row["thematic_line"]: row["scheduled_count"] for row in result["thematic_line_summary"]}
    for name, count in counts.items():
        assert summary[name] == count


def test_sql_session_count_matches_eligible_articles(agenda):
    _, result, _, _ = agenda
    quote = connection.ops.quote_name
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT COUNT(*), COUNT(DISTINCT articulo_id) FROM {quote(AgendaSesion._meta.db_table)}")
        total, unique_articles = cursor.fetchone()
        cursor.execute(
            f"SELECT COUNT(*) FROM {quote(Article._meta.db_table)} WHERE status = %s AND is_enabled = %s",
            [ArticleStatus.AVAL_PRESENTACION, True],
        )
        eligible = cursor.fetchone()[0]
    assert total == unique_articles == eligible == result["total_eligible_articles"] == 150


def test_generation_finishes_within_eight_seconds(agenda, record_property):
    config, result, _, elapsed = agenda
    record_property("articles", 150)
    record_property("duration_minutes", config["duracion_ponencia_minutos"])
    record_property("measured_seconds", elapsed)
    print(f"150 artículos, ponencias {config['duracion_ponencia_minutos']} min: {elapsed:.6f} s")
    assert elapsed <= 8
    assert 0 <= result["execution_time_seconds"] <= 8
