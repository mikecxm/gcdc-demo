import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileCheck2,
  FileText,
  RefreshCw,
} from 'lucide-react';
import { useAuth } from '../../context/SessionContext';
import {
  getMyReviewerAssignments,
  getReviewApiErrorMessage,
} from '../../services/reviewsService';
import { getStatusBadgeConfig } from '../../types/article';
import type { PresentationAvalSummary } from '../../types/presentationAval';
import type { ReviewerAssignment } from '../../types/reviews';
import { PresentationComparisonModal } from './PresentationComparisonModal';

export const PresentationAvalView = () => {
  const { isAuthenticated, session } = useAuth();
  const role = session?.activeRole;
  const canReview = isAuthenticated && role === 'COMITE';

  const [assignments, setAssignments] = useState<ReviewerAssignment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [selectedArticle, setSelectedArticle] = useState<{
    articleId: number;
    articleTitle: string;
    thematicLine: string;
  } | null>(null);

  useEffect(() => {
    if (!canReview) return;
    let active = true;
    setError(null);

    getMyReviewerAssignments()
      .then((data) => {
        if (!active) return;
        const eligible = data.filter(
          (item) =>
            item.article_status === 'ACEPTADO' ||
            item.article_status === 'AVAL_PRESENTACION'
        );
        setAssignments(eligible);
      })
      .catch((cause: unknown) => {
        if (active) setError(getReviewApiErrorMessage(cause));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [canReview, refreshKey]);

  const handleVoteRecorded = (updated: PresentationAvalSummary) => {
    setAssignments((current) =>
      current.map((item) =>
        item.article_id !== updated.article_id
          ? item
          : {
              ...item,
              article_status: updated.article_status,
              has_corrected_version: updated.has_corrected_version,
              corrected_version_number: updated.corrected_version?.version_number ?? null,
              presentation_aval_approved_count: updated.approved_count,
              presentation_aval_total_reviewers: updated.total_reviewers,
              my_presentation_aval: updated.my_approval?.decision ?? item.my_presentation_aval,
            }
      )
    );
    setSuccess(
      updated.article_status === 'AVAL_PRESENTACION'
        ? 'El artículo alcanzó la mayoría requerida y pasó a Con aval para presentación.'
        : 'Tu decisión de aval para presentación fue registrada.'
    );
  };

  if (!canReview) {
    return (
      <p
        className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        data-testid="hu14-error-alert"
        role="alert"
      >
        La gestión del aval para presentación está disponible únicamente para jurados del Comité.
      </p>
    );
  }

  return (
    <section
      className="min-w-0 space-y-6 text-left"
      data-testid="hu14-presentation-aval-view"
    >
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-2">
          <span className="symposia-page-eyebrow">
            CONFERENCIA SYMPOSIA 2026 · PRESENTACIÓN
          </span>
          <h1 className="symposia-page-title">
            <FileCheck2 className="h-7 w-7 shrink-0 text-indigo-600" />
            Aval para presentación
          </h1>
          <p className="symposia-page-description">
            Compara la versión inicial evaluada con la versión corregida de tus artículos asignados
            y registra tu decisión de aval para presentación.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setIsLoading(true);
            setRefreshKey((key) => key + 1);
          }}
          disabled={isLoading}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
          Actualizar
        </button>
      </header>

      {success && (
        <p
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
          data-testid="hu14-success-alert"
          role="status"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          {success}
        </p>
      )}

      {error && (
        <p
          className="flex min-w-0 items-start gap-2 break-words rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
          data-testid="hu14-error-alert"
          role="alert"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </p>
      )}

      {isLoading ? (
        <div
          className="animate-pulse rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500"
          role="status"
        >
          Cargando tus artículos asignados para aval…
        </div>
      ) : !error && assignments.length === 0 ? (
        <div
          className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600"
          role="status"
        >
          No tienes artículos aceptados pendientes de aval para presentación.
        </div>
      ) : (
        <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
          {assignments.map((assignment) => {
            const badge = getStatusBadgeConfig(assignment.article_status);
            const BadgeIcon = badge.icon;
            const approvedCount = assignment.presentation_aval_approved_count ?? 0;
            const totalReviewers = assignment.presentation_aval_total_reviewers || 3;
            const hasCorrected = Boolean(assignment.has_corrected_version);
            const myVote = assignment.my_presentation_aval ?? null;

            return (
              <article
                key={assignment.id}
                className="min-w-0 space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5"
                data-testid={`hu14-aval-card-${assignment.article_id}`}
              >
                <div className="flex min-w-0 items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="break-words text-base font-bold text-slate-900">
                      {assignment.article_title}
                    </h2>
                    <p className="mt-1 break-words text-xs text-slate-500">
                      Línea temática: {assignment.thematic_line}
                    </p>
                  </div>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                    data-testid={`hu14-status-badge-${assignment.article_id}`}
                  >
                    <BadgeIcon className="h-3.5 w-3.5" aria-hidden="true" />
                    {badge.label}
                  </span>
                </div>

                <div className="space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs text-slate-700">
                  <p>
                    <span className="font-semibold">Versión corregida: </span>
                    {hasCorrected
                      ? `Disponible (v${assignment.corrected_version_number})`
                      : 'Pendiente de carga por el autor'}
                  </p>
                  <p data-testid={`hu14-aval-progress-${assignment.article_id}`}>
                    <span className="font-semibold">Consenso: </span>
                    {approvedCount} de {totalReviewers} jurados han otorgado aval
                  </p>
                </div>

                {myVote && (
                  <span
                    className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${
                      myVote === 'AVALADO'
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                        : 'border-rose-200 bg-rose-50 text-rose-800'
                    }`}
                    data-testid="hu14-already-voted-badge"
                  >
                    Tu voto: {myVote === 'AVALADO' ? 'Avalado' : 'No avalado'}
                  </span>
                )}

                <button
                  type="button"
                  onClick={() =>
                    setSelectedArticle({
                      articleId: assignment.article_id,
                      articleTitle: assignment.article_title,
                      thematicLine: assignment.thematic_line,
                    })
                  }
                  data-testid={`hu14-open-presentation-aval-btn-${assignment.article_id}`}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
                >
                  <FileText className="h-4 w-4" />
                  {myVote ? 'Ver comparativa y voto' : 'Revisar comparativa y votar aval'}
                </button>
              </article>
            );
          })}
        </div>
      )}

      {selectedArticle && (
        <PresentationComparisonModal
          articleId={selectedArticle.articleId}
          articleTitle={selectedArticle.articleTitle}
          thematicLine={selectedArticle.thematicLine}
          onClose={() => setSelectedArticle(null)}
          onVoteRecorded={handleVoteRecorded}
        />
      )}
    </section>
  );
};
