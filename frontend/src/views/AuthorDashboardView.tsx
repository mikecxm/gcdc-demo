import {
  lazy,
  Suspense,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import type { ApexOptions } from 'apexcharts';
import {
  AlertCircle,
  CalendarDays,
  CheckCircle2,
  Clock3,
  FileText,
  RefreshCw,
  Send,
  Star,
} from 'lucide-react';
import {
  getAuthorDashboard,
  getAuthorDashboardErrorMessage,
} from '../services/authorDashboardApi';
import type {
  AuthorArticleDashboard,
  AuthorDashboardResponse,
} from '../types/authorDashboard';

const ReactApexChart = lazy(() => import('react-apexcharts'));

interface AuthorDashboardViewProps {
  onStartSubmission?: () => void;
  onNavigateToCorrection?: (articleId: number) => void;
  onNavigateToFinal?: (articleId: number) => void;
}

const STATUS_LABELS: Record<string, string> = {
  POSTULADO: 'Postulado',
  EN_REVISION: 'En evaluación',
  ACEPTADO: 'Aceptado',
  RECHAZADO: 'Rechazado',
  AVAL_PRESENTACION: 'Aval para presentación',
  AVAL_PUBLICACION: 'Aval para publicación',
  DESHABILITADO: 'Deshabilitado',
};

const STATUS_STYLES: Record<string, string> = {
  POSTULADO: 'bg-amber-50 text-amber-700',
  EN_REVISION: 'bg-blue-50 text-blue-700',
  ACEPTADO: 'bg-emerald-50 text-emerald-700',
  RECHAZADO: 'bg-rose-50 text-rose-700',
  AVAL_PRESENTACION: 'bg-violet-50 text-violet-700',
  AVAL_PUBLICACION: 'bg-cyan-50 text-cyan-700',
  DESHABILITADO: 'bg-slate-100 text-slate-600',
};

const dateFormatter = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

const dateOnlyFormatter = new Intl.DateTimeFormat('es-CO', {
  dateStyle: 'medium',
});

const bogotaDateFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Bogota',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

const formatDate = (value: string | null): string => {
  if (!value) return 'Sin fecha registrada';

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Fecha no disponible';

  return /^\d{4}-\d{2}-\d{2}$/.test(value)
    ? dateOnlyFormatter.format(new Date(`${value}T00:00:00`))
    : dateFormatter.format(date);
};

const getCalendarDay = (value: string): number | null => {
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  const date = dateOnly
    ? new Date(
        Number(dateOnly[1]),
        Number(dateOnly[2]) - 1,
        Number(dateOnly[3])
      )
    : new Date(value);

  if (Number.isNaN(date.getTime())) return null;
  return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
};

const getDaysUntil = (value: string): number | null => {
  const deadline = getCalendarDay(value);
  const todayParts = Object.fromEntries(
    bogotaDateFormatter
      .formatToParts(new Date())
      .map(({ type, value: partValue }) => [type, partValue])
  );
  const today = Date.UTC(
    Number(todayParts.year),
    Number(todayParts.month) - 1,
    Number(todayParts.day)
  );
  if (deadline === null) return null;
  return Math.round((deadline - today) / 86_400_000);
};

const getUpcomingDeadlines = (articles: AuthorArticleDashboard[]) =>
  articles.flatMap((article) => {
    const deadlines = [
      {
        id: 'correction',
        label: 'La versión corregida',
        dueAt: article.deadlines.corrected_version.due_at,
        eligible:
          article.status === 'ACEPTADO' &&
          article.permissions.can_submit_correction,
      },
      {
        id: 'final',
        label: 'La entrega final y copyright',
        dueAt: article.deadlines.final_submission.due_at,
        eligible:
          article.status === 'AVAL_PRESENTACION' &&
          article.permissions.can_submit_final,
      },
    ];

    return deadlines.flatMap((deadline) => {
      if (!deadline.eligible || !deadline.dueAt) return [];
      const daysRemaining = getDaysUntil(deadline.dueAt);
      if (daysRemaining === null || daysRemaining < 0 || daysRemaining > 7) {
        return [];
      }

      return [{ ...deadline, article, daysRemaining }];
    });
  });

const getStatusLabel = (status: string): string =>
  STATUS_LABELS[status] ?? status;

const getStatusStyle = (status: string): string =>
  STATUS_STYLES[status] ?? 'bg-slate-100 text-slate-600';

const getAction = (article: AuthorArticleDashboard) => {
  if (
    article.status === 'ACEPTADO' &&
    article.permissions.can_submit_correction
  ) {
    return 'correction';
  }

  if (
    article.status === 'AVAL_PRESENTACION' &&
    article.permissions.can_submit_final
  ) {
    return 'final';
  }

  return null;
};

const MetricCard = ({
  label,
  value,
  description,
  icon: Icon,
}: {
  label: string;
  value: number;
  description: string;
  icon: typeof FileText;
}) => (
  <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-500">{label}</p>
        <p className="mt-2 text-3xl font-bold text-slate-900">{value}</p>
        <p className="mt-1 text-xs text-slate-500">{description}</p>
      </div>
      <span className="rounded-xl bg-indigo-50 p-3 text-indigo-700">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
    </div>
  </article>
);

const EvaluationRadar = ({
  article,
}: {
  article: AuthorArticleDashboard;
}) => {
  const evaluation = article.evaluation;

  const options = useMemo<ApexOptions>(
    () => ({
      chart: {
        type: 'radar',
        toolbar: { show: false },
        animations: { enabled: true, speed: 500 },
        fontFamily: 'inherit',
      },
      xaxis: {
        categories: [
          'Originalidad',
          'Calidad técnica',
          'Pertinencia',
        ],
        labels: {
          style: {
            colors: ['#475569', '#475569', '#475569'],
            fontSize: '12px',
          },
        },
      },
      yaxis: {
        min: 0,
        max: 100,
        tickAmount: 5,
        labels: {
          formatter: (value) => `${Math.round(value)}%`,
        },
      },
      stroke: { width: 2 },
      fill: { opacity: 0.2 },
      markers: { size: 4 },
      dataLabels: {
        enabled: true,
        formatter: (value) => `${Math.round(Number(value))}%`,
      },
      colors: ['#6366f1'],
      tooltip: {
        y: {
          formatter: (value) => `${(value ?? 0).toFixed(1)}%`,
        },
      },
    }),
    []
  );

  if (!evaluation) return null;

  const series = [
    {
      name: 'Calificación',
      data: [
        evaluation.originality,
        evaluation.technical_quality,
        evaluation.relevance,
      ].map((dimension) =>
        Math.round((dimension.score / dimension.max_score) * 100)
      ),
    },
  ];

  return (
    <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
      <div className="mb-2 flex items-center gap-2">
        <Star className="h-5 w-5 text-indigo-600" aria-hidden="true" />
        <h3 className="font-semibold text-slate-900">
          Evaluación oficial
        </h3>
      </div>
      <p className="text-xs text-slate-500">
        Resultados normalizados sobre 100%.
      </p>
      <div className="min-w-0">
        <Suspense
          fallback={
            <div className="flex h-64 items-center justify-center text-sm text-slate-500">
              Cargando gráfico...
            </div>
          }
        >
          <ReactApexChart
            type="radar"
            height={280}
            options={options}
            series={series}
          />
        </Suspense>
      </div>
      <div
        aria-label="Promedios de evaluación"
        data-testid="author-evaluation-values"
        className="grid gap-2 text-sm text-slate-700 sm:grid-cols-3"
      >
        <p>
          Originalidad: {evaluation.originality.score.toFixed(2)}/
          {evaluation.originality.max_score.toFixed(2)}
        </p>
        <p>
          Calidad técnica: {evaluation.technical_quality.score.toFixed(2)}/
          {evaluation.technical_quality.max_score.toFixed(2)}
        </p>
        <p>
          Pertinencia: {evaluation.relevance.score.toFixed(2)}/
          {evaluation.relevance.max_score.toFixed(2)}
        </p>
      </div>
    </section>
  );
};

const ArticleCard = ({
  article,
  onNavigateToCorrection,
  onNavigateToFinal,
}: {
  article: AuthorArticleDashboard;
  onNavigateToCorrection?: (articleId: number) => void;
  onNavigateToFinal?: (articleId: number) => void;
}) => {
  const action = getAction(article);

  return (
    <article
      data-testid={`author-article-${article.id}`}
      className="min-w-0 space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
    >
      <div className="flex min-w-0 flex-col justify-between gap-3 sm:flex-row sm:items-start">
        <div className="min-w-0">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-400">
            Artículo #{article.id}
          </p>
          <h3 className="break-words text-lg font-semibold text-slate-900">
            {article.title}
          </h3>
          <p className="mt-1 text-sm text-slate-500">
            Etapa actual: {article.current_stage}
          </p>
        </div>
        <span
          data-testid={`author-article-status-${article.id}`}
          className={`w-fit shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${getStatusStyle(article.status)}`}
        >
          {getStatusLabel(article.status)}
        </span>
      </div>

      <div className="grid min-w-0 grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="min-w-0">
          <h4 className="mb-4 flex items-center gap-2 font-semibold text-slate-800">
            <Clock3 className="h-4 w-4" aria-hidden="true" />
            Ciclo editorial
          </h4>

          {article.timeline.length === 0 ? (
            <p className="text-sm text-slate-500">
              No hay hitos registrados.
            </p>
          ) : (
            <ol className="space-y-4">
              {article.timeline.map((event) => (
                <li key={event.id} className="flex gap-3">
                  <span className="mt-0.5 shrink-0">
                    {event.status === 'COMPLETED' ? (
                      <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                    ) : event.status === 'CURRENT' ? (
                      <Clock3 className="h-5 w-5 text-indigo-600" />
                    ) : (
                      <span className="block h-5 w-5 rounded-full border-2 border-slate-300" />
                    )}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-800">
                      {event.label}
                    </p>
                    <p className="text-xs text-slate-500">
                      {event.status === 'PENDING'
                        ? 'Pendiente'
                        : formatDate(event.date)}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="min-w-0 space-y-4">
          <h4 className="flex items-center gap-2 font-semibold text-slate-800">
            <CalendarDays className="h-4 w-4" aria-hidden="true" />
            Fechas importantes
          </h4>

          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-sm font-medium text-slate-700">
              Versión corregida
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Límite: {formatDate(article.deadlines.corrected_version.due_at)}
            </p>
            {article.deadlines.corrected_version.completed_at && (
              <p className="mt-1 text-xs text-emerald-700">
                Completada: {formatDate(article.deadlines.corrected_version.completed_at)}
              </p>
            )}
          </div>

          <div className="rounded-xl bg-slate-50 p-3">
            <p className="text-sm font-medium text-slate-700">
              Entrega final y copyright
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Límite: {formatDate(article.deadlines.final_submission.due_at)}
            </p>
            {article.deadlines.final_submission.completed_at && (
              <p className="mt-1 text-xs text-emerald-700">
                Completada: {formatDate(article.deadlines.final_submission.completed_at)}
              </p>
            )}
          </div>
        </section>
      </div>

      {article.evaluation ? (
        <EvaluationRadar article={article} />
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 p-4 text-sm text-slate-500">
          El dictamen oficial todavía no está disponible.
        </div>
      )}

      <section className="min-w-0">
        <h4 className="mb-3 font-semibold text-slate-800">
          Retroalimentación
        </h4>
        {article.feedback.length === 0 ? (
          <p className="text-sm text-slate-500">
            No hay retroalimentación disponible.
          </p>
        ) : (
          <ul className="space-y-3">
            {article.feedback.map((item) => (
              <li
                key={item.id}
                className="rounded-xl border border-slate-100 bg-slate-50 p-3"
              >
                <p className="break-words text-sm text-slate-700">
                  {item.message}
                </p>
                <p className="mt-2 text-xs text-slate-400">
                  {formatDate(item.created_at)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      {action === 'correction' && (
        <button
          type="button"
          data-testid={`author-correction-${article.id}`}
          onClick={() => onNavigateToCorrection?.(article.id)}
          disabled={!onNavigateToCorrection}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          Subir corrección
        </button>
      )}

      {action === 'final' && (
        <button
          type="button"
          onClick={() => onNavigateToFinal?.(article.id)}
          disabled={!onNavigateToFinal}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
        >
          <Send className="h-4 w-4" aria-hidden="true" />
          Subir versión final y copyright
        </button>
      )}
    </article>
  );
};

export const AuthorDashboardView = ({
  onStartSubmission,
  onNavigateToCorrection,
  onNavigateToFinal,
}: AuthorDashboardViewProps) => {
  const [dashboard, setDashboard] = useState<AuthorDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const hasLoadedDashboard = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    const loadDashboard = async () => {
      if (!hasLoadedDashboard.current) setLoading(true);
      setError(null);

      try {
        const result = await getAuthorDashboard(controller.signal);
        if (!controller.signal.aborted) {
          setDashboard(result);
          hasLoadedDashboard.current = true;
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setError(getAuthorDashboardErrorMessage(requestError));
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    };

    void loadDashboard();

    return () => controller.abort();
  }, [reloadKey]);

  useEffect(() => {
    const refreshIfVisible = () => {
      if (document.visibilityState === 'visible') {
        setReloadKey((value) => value + 1);
      }
    };
    const intervalId = window.setInterval(refreshIfVisible, 15_000);
    document.addEventListener('visibilitychange', refreshIfVisible);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener('visibilitychange', refreshIfVisible);
    };
  }, []);

  const metrics = useMemo(() => {
    const articles = dashboard?.articles ?? [];

    return {
      total: articles.length,
      inEvaluation: articles.filter((article) => article.status === 'EN_REVISION').length,
      accepted: articles.filter((article) =>
        ['ACEPTADO', 'AVAL_PRESENTACION', 'AVAL_PUBLICACION'].includes(article.status)
      ).length,
    };
  }, [dashboard]);

  if (loading) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <div className="flex items-center gap-3 text-sm text-slate-500">
          <RefreshCw className="h-5 w-5 animate-spin" />
          Cargando tu dashboard...
        </div>
      </div>
    );
  }

  if (error && !dashboard) {
    return (
      <section className="mx-auto max-w-2xl rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-sm">
        <AlertCircle className="mx-auto h-9 w-9 text-rose-600" />
        <h2 className="mt-3 font-semibold text-slate-900">
          No pudimos cargar tu dashboard
        </h2>
        <p className="mt-2 text-sm text-slate-600">{error}</p>
        <button
          type="button"
          onClick={() => setReloadKey((value) => value + 1)}
          className="mt-5 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          <RefreshCw className="h-4 w-4" />
          Reintentar
        </button>
      </section>
    );
  }

  const articles = dashboard?.articles ?? [];
  const upcomingDeadlines = getUpcomingDeadlines(articles);

  return (
    <main className="mx-auto w-full min-w-0 max-w-7xl space-y-6 pb-8">
      <header className="flex min-w-0 flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            Mi dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Consulta el avance de tus artículos y sus próximas actividades.
          </p>
        </div>
        {onStartSubmission && (
          <button
            type="button"
            onClick={onStartSubmission}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-3 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <Send className="h-4 w-4" />
            Postular artículo
          </button>
        )}
      </header>

      <section className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard
          label="Mis artículos"
          value={metrics.total}
          description="Artículos registrados"
          icon={FileText}
        />
        <MetricCard
          label="En evaluación"
          value={metrics.inEvaluation}
          description="Pendientes de dictamen"
          icon={Clock3}
        />
        <MetricCard
          label="Aceptados y con aval"
          value={metrics.accepted}
          description="Artículos con resultado favorable"
          icon={CheckCircle2}
        />
      </section>

      {error && (
        <p
          role="status"
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800"
        >
          No se pudo actualizar el dashboard. Se muestran los últimos datos cargados.
        </p>
      )}

      {upcomingDeadlines.map((deadline) => (
        <div
          key={`${deadline.article.id}-${deadline.id}`}
          role="alert"
          data-testid={`author-deadline-alert-${deadline.article.id}-${deadline.id}`}
          className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900"
        >
          <CalendarDays className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <p className="text-sm">
            {deadline.label} de <strong>{deadline.article.title}</strong>{' '}
            {deadline.daysRemaining === 0
              ? 'vence hoy'
              : deadline.daysRemaining === 1
                ? 'vence mañana'
                : `vence en ${deadline.daysRemaining} días`}
            {' '}({formatDate(deadline.dueAt)}).
          </p>
        </div>
      ))}

      <section className="min-w-0 space-y-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Mis artículos
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Seguimiento individual de cada postulación.
          </p>
        </div>

        {articles.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-12 text-center">
            <FileText className="mx-auto h-10 w-10 text-slate-400" />
            <h3 className="mt-3 font-semibold text-slate-800">
              Todavía no tienes artículos registrados
            </h3>
            <p className="mt-1 text-sm text-slate-500">
              Cuando realices una postulación, podrás consultar aquí su avance.
            </p>
            {onStartSubmission && (
              <button
                type="button"
                onClick={onStartSubmission}
                className="mt-5 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Postular artículo
              </button>
            )}
          </div>
        ) : (
          articles.map((article) => (
            <ArticleCard
              key={article.id}
              article={article}
              onNavigateToCorrection={onNavigateToCorrection}
              onNavigateToFinal={onNavigateToFinal}
            />
          ))
        )}
      </section>
    </main>
  );
};

export default AuthorDashboardView;

