import type { ScheduleGenerateResponse } from '../../types/schedule';

interface SchedulePreviewProps {
  schedule: ScheduleGenerateResponse;
}

const formatDay = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  return new Intl.DateTimeFormat('es', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date(year, month - 1, day));
};

export const SchedulePreview = ({ schedule }: SchedulePreviewProps) => (
  <section
    data-testid="hu16-schedule-preview"
    aria-labelledby="schedule-preview-title"
    className="space-y-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
  >
    <div>
      <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
        Generación completada
      </p>
      <h2 id="schedule-preview-title" className="mt-1 text-xl font-bold text-slate-900">
        Agenda generada
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        La agenda se generó y guardó en el servidor. Configuración #{schedule.config_id}.
      </p>
    </div>

    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div className="rounded-xl bg-slate-50 p-3">
        <dt className="text-xs text-slate-500">Artículos elegibles</dt>
        <dd className="mt-1 text-lg font-semibold text-slate-900">
          {schedule.total_eligible_articles}
        </dd>
      </div>
      <div className="rounded-xl bg-emerald-50 p-3">
        <dt className="text-xs text-emerald-700">Programados</dt>
        <dd className="mt-1 text-lg font-semibold text-emerald-900">
          {schedule.scheduled_count}
        </dd>
      </div>
      <div className="rounded-xl bg-amber-50 p-3">
        <dt className="text-xs text-amber-700">No programados</dt>
        <dd className="mt-1 text-lg font-semibold text-amber-900">
          {schedule.unscheduled_count}
        </dd>
      </div>
      <div className="rounded-xl bg-slate-50 p-3">
        <dt className="text-xs text-slate-500">Tiempo del servidor</dt>
        <dd className="mt-1 text-lg font-semibold text-slate-900">
          {schedule.execution_time_seconds} s
        </dd>
      </div>
    </dl>

    <section aria-labelledby="schedule-thematic-summary-title">
      <h3 id="schedule-thematic-summary-title" className="text-sm font-semibold text-slate-900">
        Artículos programados por línea temática
      </h3>
      <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {schedule.thematic_line_summary.map((line) => (
          <li
            key={line.thematic_line}
            className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 text-sm"
          >
            <span className="text-slate-700">{line.thematic_line}</span>
            <span className="rounded-full bg-indigo-50 px-2.5 py-1 font-semibold text-indigo-700">
              {line.scheduled_count}
            </span>
          </li>
        ))}
      </ul>
    </section>

    <section aria-labelledby="schedule-unscheduled-title">
      <h3 id="schedule-unscheduled-title" className="text-sm font-semibold text-slate-900">
        Artículos no programados ({schedule.unscheduled_count})
      </h3>
      {schedule.unscheduled_articles.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">Todos los artículos elegibles fueron programados.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {schedule.unscheduled_articles.map((article) => (
            <li
              key={article.article_id}
              className="rounded-xl border border-amber-200 bg-amber-50 p-3"
            >
              <p className="text-sm font-semibold text-slate-900">
                {article.title}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                {article.thematic_line} · {article.reason}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>

    <section aria-labelledby="schedule-matrix-title">
      <h3 id="schedule-matrix-title" className="text-sm font-semibold text-slate-900">
        Matriz de horarios por día y sala
      </h3>
      {schedule.schedule_matrix.length === 0 ? (
        <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
          El servidor no devolvió sesiones programadas.
        </p>
      ) : (
        <div className="mt-3 space-y-5">
          {schedule.schedule_matrix.map((day) => (
            <section
              key={day.dia_semana}
              aria-label={formatDay(day.dia_semana)}
              className="rounded-xl border border-slate-200 p-4"
            >
              <h4 className="font-semibold capitalize text-slate-900">
                {formatDay(day.dia_semana)}
              </h4>
              <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {day.salas.map((room, roomIndex) => (
                  <section
                    key={`${day.dia_semana}-${room.nombre_sala}-${roomIndex}`}
                    aria-label={`Sala ${room.nombre_sala}`}
                    className="rounded-xl bg-slate-50 p-3"
                  >
                    <h5 className="text-sm font-semibold text-slate-800">
                      {room.nombre_sala}
                    </h5>
                    <ul className="mt-2 space-y-2">
                      {room.sesiones.map((session) => (
                        <li
                          key={session.id}
                          className="rounded-lg border border-slate-200 bg-white p-3"
                        >
                          <p className="text-xs font-semibold text-indigo-700">
                            {session.hora_inicio.slice(0, 5)}–{session.hora_fin.slice(0, 5)}
                          </p>
                          <p className="mt-1 text-sm font-medium text-slate-900">
                            {session.titulo_articulo}
                          </p>
                          <p className="mt-1 text-xs text-slate-600">
                            {session.linea_tematica} · {session.autor_responsable}
                          </p>
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </section>
  </section>
);
