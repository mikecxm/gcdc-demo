export const EDITORIAL_STATUSES = [
  'POSTULADO',
  'EN_REVISION',
  'ACEPTADO',
  'RECHAZADO',
  'AVAL_PRESENTACION',
  'AVAL_PUBLICACION',
  'DESHABILITADO',
] as const;

export type EditorialStatus = (typeof EDITORIAL_STATUSES)[number];

export const EDITORIAL_STATUS_LABELS: Record<EditorialStatus, string> = {
  POSTULADO: 'Postulado',
  EN_REVISION: 'En evaluación',
  ACEPTADO: 'Aceptado',
  RECHAZADO: 'Rechazado',
  AVAL_PRESENTACION: 'Aval para presentación',
  AVAL_PUBLICACION: 'Aval para publicación',
  DESHABILITADO: 'Deshabilitado',
};

/**
 * Contrato esperado para GET /api/v1/analytics/admin-dashboard/.
 *
 * Contrato propuesto:
 * - generated_at es una fecha ISO 8601.
 * - editorial_status_distribution cuenta artículos por estado actual; puede
 *   omitir estados sin registros. Incluye los siete estados del modelo.
 * - articles_by_thematic_line contiene solo líneas oficiales del backend,
 *   identificadas por ID y nombre. postulated_count cuenta POSTULADO;
 *   accepted_count suma ACEPTADO, AVAL_PRESENTACION y AVAL_PUBLICACION.
 *   Los agregados de ambas columnas deben coincidir con sus estados globales.
 * - acceptanceRate se deriva como aceptados / (aceptados + RECHAZADO); si no
 *   hay dictámenes finales, frontend muestra que no está disponible.
 * - evaluation_progress.expected_total cuenta espacios de evaluación
 *   esperados para los artículos elegibles (tres por artículo), no
 *   asignaciones existentes; completed_total cuenta evaluaciones realmente
 *   registradas. Debe cumplirse 0 <= completed_total <= expected_total.
 * - DESHABILITADO se informa en la distribución, pero se excluye de KPI
 *   activos y totales por línea.
 *
 * Ejemplo estructural (sin cifras predeterminadas):
 * {
 *   generated_at: string,
 *   editorial_status_distribution: [{ status, count }],
 *   articles_by_thematic_line: [
 *     { thematic_line_id, thematic_line, postulated_count, accepted_count }
 *   ],
 *   evaluation_progress: { expected_total, completed_total }
 * }
 */
export interface AdminDashboardAnalyticsResponse {
  generated_at: string;
  editorial_status_distribution: EditorialStatusCount[];
  articles_by_thematic_line: ThematicLineAnalytics[];
  evaluation_progress: EvaluationProgress;
}

export interface EditorialStatusCount {
  status: EditorialStatus;
  count: number;
}

export interface ThematicLineAnalytics {
  thematic_line_id: number;
  thematic_line: string;
  postulated_count: number;
  accepted_count: number;
}

export interface EvaluationProgress {
  expected_total: number;
  completed_total: number;
}

export interface AdminDashboardMetrics {
  postulatedArticles: number;
  acceptedArticles: number;
  acceptanceRate: number | null;
  completedEvaluations: number;
  pendingEvaluations: number;
  expectedEvaluations: number;
  evaluationCompletionRate: number;
  statusCounts: Record<EditorialStatus, number>;
}
