import axios from 'axios';
import { apiClient } from './api';
import {
  EDITORIAL_STATUSES,
  type AdminDashboardAnalyticsResponse,
  type AdminDashboardMetrics,
  type EditorialStatus,
  type EditorialStatusCount,
  type ThematicLineAnalytics,
} from '../types/analytics';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const isEditorialStatus = (value: unknown): value is EditorialStatus =>
  typeof value === 'string' &&
  EDITORIAL_STATUSES.some((status) => status === value);

const isCount = (value: unknown): value is number =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;

const parseStatusDistribution = (value: unknown): EditorialStatusCount[] => {
  if (!Array.isArray(value)) {
    throw new Error('La distribución editorial del dashboard no tiene un formato válido.');
  }

  const seenStatuses = new Set<EditorialStatus>();
  return value.map((row) => {
    if (
      !isRecord(row) ||
      !isEditorialStatus(row.status) ||
      !isCount(row.count) ||
      seenStatuses.has(row.status)
    ) {
      throw new Error('La distribución editorial del dashboard contiene datos no válidos.');
    }

    seenStatuses.add(row.status);
    return { status: row.status, count: row.count };
  });
};

const parseThematicLines = (value: unknown): ThematicLineAnalytics[] => {
  if (!Array.isArray(value)) {
    throw new Error('La distribución por línea temática no tiene un formato válido.');
  }

  const seenIds = new Set<number>();
  const seenNames = new Set<string>();
  return value.map((row) => {
    if (
      !isRecord(row) ||
      !Number.isSafeInteger(row.thematic_line_id) ||
      Number(row.thematic_line_id) <= 0 ||
      typeof row.thematic_line !== 'string' ||
      !row.thematic_line.trim() ||
      !isCount(row.postulated_count) ||
      !isCount(row.accepted_count) ||
      seenIds.has(Number(row.thematic_line_id)) ||
      seenNames.has(row.thematic_line.trim())
    ) {
      throw new Error('La distribución por línea temática contiene datos no válidos.');
    }

    const line = {
      thematic_line_id: Number(row.thematic_line_id),
      thematic_line: row.thematic_line.trim(),
      postulated_count: row.postulated_count,
      accepted_count: row.accepted_count,
    };
    seenIds.add(line.thematic_line_id);
    seenNames.add(line.thematic_line);
    return line;
  });
};

export const validateAdminDashboardAnalytics = (
  value: unknown
): AdminDashboardAnalyticsResponse => {
  if (
    !isRecord(value) ||
    typeof value.generated_at !== 'string' ||
    Number.isNaN(Date.parse(value.generated_at)) ||
    !isRecord(value.evaluation_progress) ||
    !isCount(value.evaluation_progress.expected_total) ||
    !isCount(value.evaluation_progress.completed_total)
  ) {
    throw new Error('El dashboard analítico recibió una respuesta incompleta o no válida.');
  }

  const editorialStatusDistribution = parseStatusDistribution(
    value.editorial_status_distribution
  );
  const thematicLines = parseThematicLines(value.articles_by_thematic_line);
  const evaluationProgress = {
    expected_total: value.evaluation_progress.expected_total,
    completed_total: value.evaluation_progress.completed_total,
  };

  if (evaluationProgress.completed_total > evaluationProgress.expected_total) {
    throw new Error('Las evaluaciones completadas superan el total esperado.');
  }

  const statusCounts = new Map(
    editorialStatusDistribution.map(({ status, count }) => [status, count])
  );
  const postulatedByLine = thematicLines.reduce(
    (total, line) => total + line.postulated_count,
    0
  );
  const acceptedByLine = thematicLines.reduce(
    (total, line) => total + line.accepted_count,
    0
  );
  const acceptedOutcomes =
    (statusCounts.get('ACEPTADO') ?? 0) +
    (statusCounts.get('AVAL_PRESENTACION') ?? 0) +
    (statusCounts.get('AVAL_PUBLICACION') ?? 0);

  if (
    postulatedByLine !== (statusCounts.get('POSTULADO') ?? 0) ||
    acceptedByLine !== acceptedOutcomes
  ) {
    throw new Error(
      'Los totales por línea temática no coinciden con la distribución editorial.'
    );
  }

  return {
    generated_at: value.generated_at,
    editorial_status_distribution: editorialStatusDistribution,
    articles_by_thematic_line: thematicLines,
    evaluation_progress: evaluationProgress,
  };
};

export const getAdminDashboardMetrics = (
  data: AdminDashboardAnalyticsResponse
): AdminDashboardMetrics => {
  const statusCounts = Object.fromEntries(
    EDITORIAL_STATUSES.map((status) => [
      status,
      data.editorial_status_distribution.find((row) => row.status === status)?.count ?? 0,
    ])
  ) as Record<EditorialStatus, number>;
  const acceptedOutcomes =
    statusCounts.ACEPTADO +
    statusCounts.AVAL_PRESENTACION +
    statusCounts.AVAL_PUBLICACION;
  const finalizedArticles = acceptedOutcomes + statusCounts.RECHAZADO;
  const { expected_total: expectedEvaluations, completed_total: completedEvaluations } =
    data.evaluation_progress;

  return {
    postulatedArticles: statusCounts.POSTULADO,
    acceptedArticles: acceptedOutcomes,
    acceptanceRate:
      finalizedArticles > 0 ? acceptedOutcomes / finalizedArticles : null,
    completedEvaluations,
    pendingEvaluations: expectedEvaluations - completedEvaluations,
    expectedEvaluations,
    evaluationCompletionRate:
      expectedEvaluations > 0 ? completedEvaluations / expectedEvaluations : 0,
    statusCounts,
  };
};

export const getAdminDashboardAnalytics = async (
  signal?: AbortSignal
): Promise<AdminDashboardAnalyticsResponse> => {
  const { data } = await apiClient.get<unknown>(
    '/analytics/admin-dashboard/',
    { signal }
  );
  return validateAdminDashboardAnalytics(data);
};

export const getAnalyticsApiErrorMessage = (error: unknown): string => {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error
      ? error.message
      : 'No se pudo cargar el dashboard analítico.';
  }

  const responseData: unknown = error.response?.data;
  if (isRecord(responseData)) {
    const detail = responseData.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const messages = detail.filter((item): item is string => typeof item === 'string');
      if (messages.length > 0) return messages.join(' · ');
    }
  }

  if (!error.response) {
    return 'No pudimos conectar con el servicio de analítica. Verifica tu conexión e inténtalo de nuevo.';
  }
  if (error.response.status === 401) {
    return 'Inicia sesión con una cuenta válida para consultar el dashboard.';
  }
  if (error.response.status === 403) {
    return 'Tu rol no tiene permiso para consultar el dashboard analítico.';
  }
  if (error.response.status === 404) {
    return 'El servicio de analítica todavía no está disponible.';
  }
  return 'No pudimos cargar el dashboard analítico. Inténtalo de nuevo más tarde.';
};
