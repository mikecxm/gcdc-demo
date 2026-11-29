import axios from 'axios';
import { apiClient } from './api';
import { getArticlePdf } from './articlesApi';
import type {
  ArticleEvaluation,
  EvaluationArticleStatus,
  EvaluationDecision,
  EvaluationSummary,
  ReviewerAssignment,
  SubmitEvaluationPayload,
  SubmitEvaluationResponse,
} from '../types/reviews';

interface EvaluateEndpointResponse {
  id: number;
  version_id: number;
  article_id: number;
  reviewer_id: number;
  originality_score: string | number;
  technical_quality_score: string | number;
  relevance_score: string | number;
  comments: string;
  decision: EvaluationDecision;
  evaluated_at: string;
  article_status: EvaluationArticleStatus;
  total_evaluations: number;
}

export const getReviewerAssignmentPdf = (
  articleId: number,
  signal: AbortSignal,
  versionNumber: number
): Promise<Blob> => getArticlePdf(articleId, signal, versionNumber);

export const getMyReviewerAssignments = async (): Promise<ReviewerAssignment[]> => {
  const { data } = await apiClient.get<ReviewerAssignment[]>('/reviews/assignments/');
  if (!Array.isArray(data)) {
    throw new Error('El servidor devolvió un formato de asignaciones no válido.');
  }
  return data;
};

export const submitArticleEvaluation = async (
  _assignmentId: number,
  payload: SubmitEvaluationPayload
): Promise<SubmitEvaluationResponse> => {
  const { data } = await apiClient.post<EvaluateEndpointResponse>(
    '/reviews/evaluate/',
    payload
  );

  const evaluation: ArticleEvaluation = {
    id: data.id,
    version_id: data.version_id,
    originality_score: Number(data.originality_score),
    technical_quality_score: Number(data.technical_quality_score),
    relevance_score: Number(data.relevance_score),
    comments: data.comments,
    decision: data.decision,
    evaluated_at: data.evaluated_at,
  };

  const verdict =
    data.article_status === 'ACEPTADO' || data.article_status === 'RECHAZADO'
      ? data.article_status
      : null;

  return {
    evaluation,
    article_status: data.article_status,
    verdict,
  };
};

export const getArticleEvaluationSummary = async (
  articleId: number
): Promise<EvaluationSummary> => {
  const { data } = await apiClient.get<EvaluationSummary>(
    `/reviews/articles/${articleId}/evaluations/summary/`
  );
  return data;
};

export const getReviewApiErrorMessage = (error: unknown): string => {
  if (!axios.isAxiosError(error)) {
    return 'No se pudo completar la evaluación. Inténtalo nuevamente.';
  }

  if (!error.response) {
    return 'No pudimos conectar con el servicio. Verifica tu conexión e inténtalo de nuevo.';
  }

  const responseData: unknown = error.response.data;
  if (typeof responseData === 'object' && responseData !== null) {
    const detail = (responseData as Record<string, unknown>).detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      return detail.filter((item): item is string => typeof item === 'string').join(' · ');
    }
    const fieldErrors = Object.values(responseData)
      .flat()
      .filter((item): item is string => typeof item === 'string');
    if (fieldErrors.length > 0) return fieldErrors.join(' · ');
  }

  switch (error.response.status) {
    case 400:
      return 'La evaluación no se pudo guardar: revisa los datos o la fecha límite.';
    case 403:
      return 'No tienes permiso para evaluar este artículo.';
    case 404:
      return 'No encontramos la información solicitada.';
    default:
      return 'No pudimos completar la solicitud. Inténtalo de nuevo más tarde.';
  }
};
