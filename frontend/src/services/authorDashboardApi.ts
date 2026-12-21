import axios from 'axios';
import { apiClient } from './api';
import { EDITORIAL_STATUSES } from '../types/analytics';
import type {
  AuthorArticleDashboard,
  AuthorDashboardResponse,
  AuthorDeadline,
  AuthorEvaluationDimension,
  AuthorFeedback,
  AuthorOfficialEvaluation,
  AuthorTimelineEvent,
  AuthorTimelineStatus,
} from '../types/authorDashboard';
import type { ArticleStatus } from '../types/article';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const isDate = (value: unknown): value is string =>
  typeof value === 'string' && !Number.isNaN(Date.parse(value));

const isArticleStatus = (value: unknown): value is ArticleStatus =>
  typeof value === 'string' &&
  EDITORIAL_STATUSES.some((status) => status === value);

const isTimelineStatus = (value: unknown): value is AuthorTimelineStatus =>
  value === 'COMPLETED' || value === 'CURRENT' || value === 'PENDING';

const parseDeadline = (value: unknown): AuthorDeadline => {
  if (
    !isRecord(value) ||
    !(value.due_at === null || isDate(value.due_at)) ||
    !(value.completed_at === null || isDate(value.completed_at))
  ) {
    throw new Error('Las fechas límite del artículo no tienen un formato válido.');
  }

  return {
    due_at: value.due_at,
    completed_at: value.completed_at,
  };
};

const parseDimension = (value: unknown): AuthorEvaluationDimension => {
  if (
    !isRecord(value) ||
    typeof value.score !== 'number' ||
    !Number.isFinite(value.score) ||
    typeof value.max_score !== 'number' ||
    !Number.isFinite(value.max_score) ||
    value.max_score <= 0 ||
    value.score < 0 ||
    value.score > value.max_score
  ) {
    throw new Error('Una dimensión de evaluación contiene una puntuación no válida.');
  }

  return { score: value.score, max_score: value.max_score };
};

const parseEvaluation = (value: unknown): AuthorOfficialEvaluation | null => {
  if (value === null) return null;
  if (!isRecord(value)) {
    throw new Error('La evaluación oficial no tiene un formato válido.');
  }

  return {
    originality: parseDimension(value.originality),
    technical_quality: parseDimension(value.technical_quality),
    relevance: parseDimension(value.relevance),
  };
};

const parseTimeline = (value: unknown): AuthorTimelineEvent[] => {
  if (!Array.isArray(value)) {
    throw new Error('La cronología del artículo no tiene un formato válido.');
  }

  const seen = new Set<string>();

  return value.map((event) => {
    if (
      !isRecord(event) ||
      typeof event.id !== 'string' ||
      !event.id.trim() ||
      seen.has(event.id) ||
      typeof event.label !== 'string' ||
      !event.label.trim() ||
      !(event.date === null || isDate(event.date)) ||
      !isTimelineStatus(event.status)
    ) {
      throw new Error('La cronología contiene eventos no válidos.');
    }

    seen.add(event.id);
    return {
      id: event.id,
      label: event.label,
      date: event.date,
      status: event.status,
    };
  });
};

const parseFeedback = (value: unknown): AuthorFeedback[] => {
  if (!Array.isArray(value)) {
    throw new Error('La retroalimentación no tiene un formato válido.');
  }

  return value.map((item) => {
    if (
      !isRecord(item) ||
      !(
      typeof item.id === 'string' ||
      (typeof item.id === 'number' && Number.isSafeInteger(item.id))
    ) ||
      typeof item.message !== 'string' ||
      !item.message.trim() ||
      !isDate(item.created_at)
    ) {
      throw new Error('La retroalimentación contiene datos no válidos.');
    }

    return {
      id: item.id,
      message: item.message,
      created_at: item.created_at,
    };
  });
};

const parseArticle = (value: unknown): AuthorArticleDashboard => {
  if (
    !isRecord(value) ||
    !Number.isSafeInteger(value.id) ||
    Number(value.id) <= 0 ||
    typeof value.title !== 'string' ||
    !value.title.trim() ||
    !isArticleStatus(value.status) ||
    !(value.submitted_at === null || isDate(value.submitted_at)) ||
    typeof value.current_stage !== 'string' ||
    !value.current_stage.trim() ||
    !isRecord(value.deadlines) ||
    !isRecord(value.permissions) ||
    typeof value.permissions.can_submit_correction !== 'boolean' ||
    typeof value.permissions.can_submit_final !== 'boolean'
  ) {
    throw new Error('Un artículo del dashboard contiene datos incompletos o no válidos.');
  }

  return {
    id: Number(value.id),
    title: value.title,
    status: value.status,
    submitted_at: value.submitted_at,
    current_stage: value.current_stage,
    timeline: parseTimeline(value.timeline),
    deadlines: {
      corrected_version: parseDeadline(value.deadlines.corrected_version),
      final_submission: parseDeadline(value.deadlines.final_submission),
    },
    evaluation: parseEvaluation(value.evaluation),
    feedback: parseFeedback(value.feedback),
    permissions: {
      can_submit_correction: value.permissions.can_submit_correction,
      can_submit_final: value.permissions.can_submit_final,
    },
  };
};

export const validateAuthorDashboard = (
  value: unknown
): AuthorDashboardResponse => {
  if (
    !isRecord(value) ||
    !isDate(value.generated_at) ||
    !Array.isArray(value.articles)
  ) {
    throw new Error('El dashboard de autor recibió una respuesta incompleta o no válida.');
  }

  const articles = value.articles.map(parseArticle);
  const ids = new Set<number>();

  for (const article of articles) {
    if (ids.has(article.id)) {
      throw new Error('El dashboard contiene artículos duplicados.');
    }
    ids.add(article.id);
  }

  return {
    generated_at: value.generated_at,
    articles,
  };
};

export const getAuthorDashboard = async (
  signal?: AbortSignal
): Promise<AuthorDashboardResponse> => {
  const response = await apiClient.get<unknown>(
    '/analytics/author-dashboard/',
    { signal }
  );

  return validateAuthorDashboard(response.data);
};

export const getAuthorDashboardErrorMessage = (error: unknown): string => {
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 401) {
      return 'Tu sesión ha expirado. Inicia sesión nuevamente.';
    }
    if (error.response?.status === 403) {
      return 'No tienes permiso para consultar este dashboard.';
    }
    if (error.response?.status === 404) {
      return 'El servicio del dashboard de autor todavía no está disponible.';
    }
    if (!error.response) {
      return 'No se pudo conectar con el servidor. Comprueba tu conexión.';
    }

    const detail = error.response.data?.detail;
    if (typeof detail === 'string' && detail.trim()) return detail;
  }

  if (error instanceof Error) return error.message;
  return 'Ocurrió un error al cargar el dashboard de autor.';
};


