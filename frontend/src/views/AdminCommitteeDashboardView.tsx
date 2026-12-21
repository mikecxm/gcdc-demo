import {
  lazy,
  Suspense,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import type { LucideIcon } from 'lucide-react';
import {
  Activity,
  AlertCircle,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  RefreshCw,
  TrendingUp,
} from 'lucide-react';
import type { ApexOptions } from 'apexcharts';
import { useAuth } from '../context/SessionContext';
import {
  getAdminDashboardAnalytics,
  getAdminDashboardMetrics,
  getAnalyticsApiErrorMessage,
} from '../services/analyticsApi';
import {
  EDITORIAL_STATUSES,
  EDITORIAL_STATUS_LABELS,
  type AdminDashboardAnalyticsResponse,
} from '../types/analytics';

const ReactApexChart = lazy(() => import('react-apexcharts'));
const numberFormatter = new Intl.NumberFormat('es-CO');
const percentageFormatter = new Intl.NumberFormat('es-CO', {
  style: 'percent',
  maximumFractionDigits: 1,
});
const formatCountTooltip = (value: number | null): string =>
  typeof value === 'number' && Number.isFinite(value)
    ? `${numberFormatter.format(value)} artículos`
    : 'Sin datos';

const STATUS_COLORS = [
  '#d97706',
  '#2563eb',
  '#059669',
  '#e11d48',
  '#7c3aed',
  '#0891b2',
  '#64748b',
];

const STATUS_LABELS = EDITORIAL_STATUSES.map(
  (status) => EDITORIAL_STATUS_LABELS[status]
);

const chartAnimations = {
  enabled: true,
  easing: 'easeinout' as const,
  speed: 650,
  animateGradually: { enabled: true, delay: 100 },
  dynamicAnimation: { enabled: true, speed: 350 },
};

interface MetricCardProps {
  title: string;
  value: string;
  description: string;
  icon: LucideIcon;
  tone: 'indigo' | 'emerald' | 'amber' | 'sky' | 'rose';
}

const METRIC_TONES: Record<MetricCardProps['tone'], string> = {
  indigo: 'bg-indigo-50 text-indigo-700',
  emerald: 'bg-emerald-50 text-emerald-700',
  amber: 'bg-amber-50 text-amber-700',
  sky: 'bg-sky-50 text-sky-700',
  rose: 'bg-rose-50 text-rose-700',
};

const MetricCard = ({
  title,
  value,
  description,
  icon: Icon,
  tone,
}: MetricCardProps) => (
  <article className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{title}</p>
        <p className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
          {value}
        </p>
      </div>
      <span className={`rounded-xl p-2.5 ${METRIC_TONES[tone]}`}>
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
    </div>
    <p className="mt-2 text-xs leading-relaxed text-slate-500">{description}</p>
  </article>
);

const DashboardSkeleton = () => (
  <div className="space-y-6" aria-label="Cargando dashboard analítico" role="status">
    <span className="sr-only">Cargando indicadores y gráficos...</span>
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
      {EDITORIAL_STATUSES.slice(0, 5).map((status) => (
        <div
          key={status}
          className="h-32 animate-pulse rounded-2xl border border-slate-200 bg-white p-5"
        >
          <div className="h-3 w-2/5 rounded bg-slate-200" />
          <div className="mt-5 h-7 w-1/3 rounded bg-slate-200" />
          <div className="mt-4 h-3 w-3/4 rounded bg-slate-100" />
        </div>
      ))}
    </div>
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      {[0, 1, 2].map((item) => (
        <div
          key={item}
          className={`h-[22rem] animate-pulse rounded-2xl border border-slate-200 bg-white p-5 ${
            item === 2 ? 'xl:col-span-2' : ''
          }`}
        >
          <div className="h-4 w-2/5 rounded bg-slate-200" />
          <div className="mt-6 h-64 rounded-xl bg-slate-100" />
        </div>
      ))}
    </div>
  </div>
);

const ChartPanel = ({
  title,
  description,
  children,
  className = '',
}: {
  title: string;
  description: string;
  children: ReactNode;
  className?: string;
}) => (
  <section
    className={`min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 ${className}`}
  >
    <div className="mb-3">
      <h2 className="text-sm font-bold text-slate-900">{title}</h2>
      <p className="mt-1 text-xs leading-relaxed text-slate-500">{description}</p>
    </div>
    {children}
  </section>
);

const ChartUnavailable = ({ message }: { message: string }) => (
  <div
    className="flex min-h-[17rem] items-center justify-center rounded-xl bg-slate-50 px-5 text-center text-sm text-slate-500"
    role="status"
  >
    {message}
  </div>
);

const isDashboardRole = (role: string | null | undefined): boolean =>
  role === 'ADMIN' || role === 'COMITE';

export const AdminCommitteeDashboardView = () => {
  const { session } = useAuth();
  const canView = isDashboardRole(session?.activeRole);
  const [data, setData] = useState<AdminDashboardAnalyticsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (!canView) return;

    const controller = new AbortController();

    getAdminDashboardAnalytics(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(getAnalyticsApiErrorMessage(cause));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, [canView, refreshKey]);

  const refreshDashboard = () => {
    setIsLoading(true);
    setError(null);
    setData(null);
    setRefreshKey((key) => key + 1);
  };

  const metrics = useMemo(
    () => (data ? getAdminDashboardMetrics(data) : null),
    [data]
  );
  const lineCategories = useMemo(
    () => data?.articles_by_thematic_line.map((line) => line.thematic_line) ?? [],
    [data]
  );
  const lineSeries = useMemo(
    () => [
      {
        name: 'Postulados',
        data: data?.articles_by_thematic_line.map((line) => line.postulated_count) ?? [],
      },
      {
        name: 'Aceptados',
        data: data?.articles_by_thematic_line.map((line) => line.accepted_count) ?? [],
      },
    ],
    [data]
  );
  const statusSeries =
    metrics === null
      ? []
      : EDITORIAL_STATUSES.map((status) => metrics.statusCounts[status]);

  const barOptions = useMemo<ApexOptions>(
    () => ({
      chart: {
        type: 'bar',
        toolbar: { show: false },
        animations: chartAnimations,
        foreColor: '#475569',
      },
      colors: ['#4f46e5', '#059669'],
      plotOptions: {
        bar: {
          horizontal: false,
          columnWidth: '54%',
          borderRadius: 5,
        },
      },
      dataLabels: { enabled: false },
      stroke: { show: true, width: 2, colors: ['transparent'] },
      xaxis: {
        categories: lineCategories,
        labels: { rotate: -20, trim: true, hideOverlappingLabels: true },
      },
      yaxis: {
        min: 0,
        forceNiceScale: true,
        labels: { formatter: (value) => numberFormatter.format(Math.round(value)) },
      },
      tooltip: {
        shared: true,
        intersect: false,
        y: { formatter: formatCountTooltip },
      },
      legend: {
        position: 'bottom',
        horizontalAlign: 'center',
        onItemClick: { toggleDataSeries: true },
      },
      grid: { borderColor: '#e2e8f0', strokeDashArray: 4 },
    }),
    [lineCategories]
  );

  const donutOptions = useMemo<ApexOptions>(
    () => ({
      chart: {
        type: 'donut',
        toolbar: { show: false },
        animations: chartAnimations,
        foreColor: '#475569',
      },
      labels: STATUS_LABELS,
      colors: STATUS_COLORS,
      dataLabels: { enabled: false },
      stroke: { colors: ['#ffffff'], width: 2 },
      plotOptions: { pie: { expandOnClick: true, donut: { size: '62%' } } },
      tooltip: {
        y: { formatter: formatCountTooltip },
      },
      legend: {
        position: 'bottom',
        horizontalAlign: 'center',
        onItemClick: { toggleDataSeries: true },
      },
    }),
    []
  );

  const radialOptions = useMemo<ApexOptions>(
    () => ({
      chart: {
        type: 'radialBar',
        toolbar: { show: false },
        animations: chartAnimations,
        foreColor: '#475569',
      },
      colors: ['#4f46e5'],
      plotOptions: {
        radialBar: {
          startAngle: -135,
          endAngle: 135,
          hollow: { size: '62%' },
          track: { background: '#e2e8f0', strokeWidth: '95%' },
          dataLabels: {
            name: {
              show: true,
              offsetY: 18,
              fontSize: '13px',
              color: '#64748b',
            },
            value: {
              show: true,
              offsetY: -18,
              fontSize: '30px',
              fontWeight: 700,
              formatter: (value) => `${Math.round(Number(value))}%`,
            },
          },
        },
      },
      labels: ['Completadas'],
      tooltip: {
        y: {
          formatter: (value) =>
            Number.isFinite(Number(value))
              ? `${Math.round(Number(value))}% de las evaluaciones esperadas`
              : 'Sin datos',
        },
      },
    }),
    []
  );

  if (!canView) {
    return (
      <section
        className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800"
        data-testid="hu19-dashboard-forbidden"
        role="alert"
      >
        El dashboard analítico está disponible únicamente para Administrador y Comité.
      </section>
    );
  }

  const hasAnyData =
    metrics !== null &&
    (statusSeries.some((count) => count > 0) || metrics.expectedEvaluations > 0);
  const hasLineData =
    lineCategories.length > 0 &&
    lineSeries.some((series) => series.data.some((count) => count > 0));
  const hasStatusData = statusSeries.some((count) => count > 0);
  const generatedAt = data ? new Date(data.generated_at) : null;
  const acceptanceRate = metrics?.acceptanceRate ?? null;

  return (
    <section
      className="min-w-0 space-y-6 text-left"
      data-testid="hu19-analytics-dashboard"
      aria-labelledby="hu19-dashboard-title"
    >
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-2">
          <span className="symposia-page-eyebrow">
            CONFERENCIA SYMPOSIA 2026 · INDICADORES
          </span>
          <h1 id="hu19-dashboard-title" className="symposia-page-title">
            <BarChart3 className="h-7 w-7 shrink-0 text-indigo-600" />
            Dashboard analítico
          </h1>
          <p className="symposia-page-description">
            Resumen editorial y avance de las evaluaciones de los tres jurados.
            Los artículos deshabilitados no cuentan como activos.
          </p>
        </div>
        <div className="flex flex-col items-start gap-2 sm:items-end">
          {generatedAt && (
            <p className="text-xs text-slate-500">
              Actualizado{' '}
              {generatedAt.toLocaleString('es-CO', {
                dateStyle: 'medium',
                timeStyle: 'short',
              })}
            </p>
          )}
          <button
            type="button"
            onClick={refreshDashboard}
            disabled={isLoading}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            data-testid="hu19-refresh-dashboard"
          >
            <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
            Actualizar
          </button>
        </div>
      </header>

      {isLoading ? (
        <DashboardSkeleton />
      ) : error ? (
        <div
          className="flex flex-col gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 sm:flex-row sm:items-center sm:justify-between"
          role="alert"
          data-testid="hu19-dashboard-error"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <p>{error}</p>
          </div>
          <button
            type="button"
            onClick={refreshDashboard}
            className="shrink-0 rounded-lg border border-rose-300 bg-white px-3 py-2 text-xs font-semibold hover:bg-rose-100"
          >
            Reintentar
          </button>
        </div>
      ) : data && metrics ? (
        <>
          {!hasAnyData && (
            <div
              className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
              role="status"
              data-testid="hu19-dashboard-empty"
            >
              Aún no hay datos analíticos disponibles para esta conferencia.
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
            <MetricCard
              title="Artículos postulados"
              value={numberFormatter.format(metrics.postulatedArticles)}
              description="En estado Postulado; excluye los deshabilitados."
              icon={FileText}
              tone="indigo"
            />
            <MetricCard
              title="Artículos aceptados"
              value={numberFormatter.format(metrics.acceptedArticles)}
              description="Aceptados, incluidos los que avanzaron a etapa de aval."
              icon={CheckCircle2}
              tone="emerald"
            />
            <MetricCard
              title="Tasa de aceptación"
              value={
                acceptanceRate === null
                  ? '—'
                  : percentageFormatter.format(acceptanceRate)
              }
              description={
                acceptanceRate === null
                  ? 'Sin artículos con dictamen final.'
                  : 'Aceptados sobre aceptados y rechazados.'
              }
              icon={TrendingUp}
              tone="sky"
            />
            <MetricCard
              title="Evaluaciones completadas"
              value={numberFormatter.format(metrics.completedEvaluations)}
              description={`De ${numberFormatter.format(metrics.expectedEvaluations)} evaluaciones esperadas para los tres jurados.`}
              icon={ClipboardCheck}
              tone="emerald"
            />
            <MetricCard
              title="Evaluaciones pendientes"
              value={numberFormatter.format(metrics.pendingEvaluations)}
              description="Esperadas menos las evaluaciones registradas."
              icon={Activity}
              tone="amber"
            />
          </div>

          <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-2">
            <ChartPanel
              title="Artículos por línea temática"
              description="Postulados y aceptados por cada línea devuelta por el servicio."
              className="xl:col-span-2"
            >
              {hasLineData ? (
                <Suspense fallback={<ChartUnavailable message="Cargando gráfica..." />}>
                  <ReactApexChart
                    type="bar"
                    height={360}
                    options={barOptions}
                    series={lineSeries}
                  />
                </Suspense>
              ) : (
                <ChartUnavailable message="No hay datos disponibles por línea temática." />
              )}
            </ChartPanel>

            <ChartPanel
              title="Distribución de estados editoriales"
              description="Incluye los estados de aval y los artículos deshabilitados."
            >
              {hasStatusData ? (
                <Suspense fallback={<ChartUnavailable message="Cargando gráfica..." />}>
                  <ReactApexChart
                    type="donut"
                    height={340}
                    options={donutOptions}
                    series={statusSeries}
                  />
                </Suspense>
              ) : (
                <ChartUnavailable message="No hay artículos para mostrar en la distribución." />
              )}
            </ChartPanel>

            <ChartPanel
              title="Avance global de evaluaciones"
              description="Evaluaciones registradas frente a las esperadas para los tres jurados."
            >
              {metrics.expectedEvaluations > 0 ? (
                <div className="flex min-h-[17rem] flex-col items-center justify-center">
                  <Suspense fallback={<ChartUnavailable message="Cargando gráfica..." />}>
                    <ReactApexChart
                      type="radialBar"
                      height={270}
                      width="100%"
                      options={radialOptions}
                      series={[
                        Math.round(metrics.evaluationCompletionRate * 1000) / 10,
                      ]}
                    />
                  </Suspense>
                  <p className="-mt-2 text-sm font-semibold text-slate-700">
                    {numberFormatter.format(metrics.completedEvaluations)} de{' '}
                    {numberFormatter.format(metrics.expectedEvaluations)} evaluaciones
                    completadas
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Las asignaciones no se cuentan como evaluaciones completadas.
                  </p>
                </div>
              ) : (
                <ChartUnavailable message="No hay evaluaciones esperadas para medir el avance." />
              )}
            </ChartPanel>
          </div>

          {!hasAnyData && (
            <p className="sr-only" data-testid="hu19-dashboard-no-data">
              Los indicadores muestran cero porque el servicio no devolvió registros.
            </p>
          )}
        </>
      ) : null}
    </section>
  );
};
