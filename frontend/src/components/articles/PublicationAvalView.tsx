import { useEffect, useState } from 'react';
import {
  AlertCircle,
  Award,
  CheckCircle2,
  Download,
  FileText,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import { useAuth } from '../../context/SessionContext';
import { getArticleApiErrorMessage, getArticles } from '../../services/articlesApi';
import {
  getFinalSubmission,
  getFinalSubmissionPdf,
  submitPublicationAval,
} from '../../services/finalSubmissionApi';
import { getMyReviewerAssignments } from '../../services/reviewsService';
import type { Article } from '../../types/article';
import type { FinalSubmissionStatus } from '../../types/finalSubmission';

interface PendingApproval {
  articleId: number;
  isApproved: boolean;
}

interface ApprovalRow {
  article: Article;
  submission: FinalSubmissionStatus;
}

const formatDate = (value: string | null): string => {
  if (!value) return 'Sin fecha registrada';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Fecha no disponible'
    : date.toLocaleString('es-CO', {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'America/Bogota',
      });
};

interface PublicationApprovalCardProps extends ApprovalRow {
  isSubmitting: boolean;
  onDecision: (articleId: number, isApproved: boolean) => void;
}

const PublicationApprovalCard = ({
  article,
  submission,
  isSubmitting,
  onDecision,
}: PublicationApprovalCardProps) => {
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<'final' | 'copyright' | null>(null);
  const [preview, setPreview] = useState<{
    url: string;
    filename: string;
  } | null>(null);
  const hasFinalSubmission =
    submission.has_final_submission && submission.version !== null;
  const isApproved = submission.publication_approval?.is_approved ?? false;
  const canDecide =
    article.status === 'AVAL_PRESENTACION' &&
    hasFinalSubmission &&
    !isApproved;

  useEffect(() => {
    if (!preview) return;
    return () => URL.revokeObjectURL(preview.url);
  }, [preview]);

  const handlePreview = async (documentType: 'final' | 'copyright') => {
    if (!submission.version) return;
    setDownloadError(null);
    setDownloading(documentType);
    try {
      const blob = await getFinalSubmissionPdf(
        article.id,
        submission.version.version_number,
        documentType
      );
      const suffix = documentType === 'final' ? 'final' : 'copyright';
      setPreview({
        url: URL.createObjectURL(blob),
        filename: `article-${article.id}-v${submission.version.version_number}-${suffix}.pdf`,
      });
    } catch (error: unknown) {
      setDownloadError(getArticleApiErrorMessage(error));
    } finally {
      setDownloading(null);
    }
  };

  return (
    <article
      className="min-w-0 space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
      data-testid={`hu15-publication-aval-card-${article.id}`}
    >
      <header className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h2 className="break-words text-base font-bold text-slate-900">{article.title}</h2>
          <p className="mt-1 break-words text-sm text-slate-500">
            {article.responsible_author.full_name} · {article.thematic_line}
          </p>
        </div>
        <span
          className={`inline-flex w-fit shrink-0 rounded-full border px-3 py-1 text-xs font-semibold ${
            article.status === 'AVAL_PUBLICACION'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : isApproved
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : submission.publication_approval
                  ? 'border-rose-200 bg-rose-50 text-rose-800'
                  : 'border-amber-200 bg-amber-50 text-amber-800'
          }`}
          data-testid={`hu15-status-badge-${article.id}`}
        >
          {article.status === 'AVAL_PUBLICACION'
            ? 'CON AVAL PARA PUBLICACIÓN'
            : isApproved
              ? 'Aprobado'
              : submission.publication_approval
                ? 'Requiere correcciones'
                : 'Pendiente de evaluación'}
        </span>
      </header>

      {!hasFinalSubmission ? (
        <p
          className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600"
          data-testid={`hu15-final-submission-pending-${article.id}`}
          role="status"
        >
          El autor aún no ha cargado la versión final y la cesión de copyright.
        </p>
      ) : (
        <>
          <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
            <p>
              <span className="font-semibold">Versión final: </span>
              {submission.version?.version_number}
            </p>
            <p className="mt-1">
              <span className="font-semibold">Fecha de entrega: </span>
              {formatDate(submission.version?.uploaded_at ?? null)}
            </p>
            {submission.publication_approval?.is_approved && (
              <p className="mt-1">
                <span className="font-semibold">Aval otorgado: </span>
                {formatDate(submission.publication_approval.approved_at)}
              </p>
            )}
          </div>

          <div className="flex min-w-0 flex-col gap-2 sm:flex-row">
            <button
              type="button"
              onClick={() => void handlePreview('final')}
              disabled={downloading !== null}
              data-testid="hu15-view-final-pdf-btn"
              aria-label={`Ver PDF final del artículo ${article.id}`}
              className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <FileText className="h-4 w-4 shrink-0" />
              {downloading === 'final' ? 'Abriendo…' : 'Ver PDF final'}
            </button>
            <button
              type="button"
              onClick={() => void handlePreview('copyright')}
              disabled={downloading !== null}
              data-testid="hu15-view-copyright-pdf-btn"
              aria-label={`Ver cesión de copyright del artículo ${article.id}`}
              className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <FileText className="h-4 w-4 shrink-0" />
              {downloading === 'copyright' ? 'Abriendo…' : 'Ver cesión de copyright'}
            </button>
          </div>
        </>
      )}

      {downloadError && (
        <p
          className="break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          data-testid={`hu15-publication-download-error-${article.id}`}
          role="alert"
        >
          {downloadError}
        </p>
      )}

      {preview && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-3 sm:p-6"
          data-testid="hu15-document-preview-modal"
          role="dialog"
          aria-modal="true"
          aria-label="Vista previa del documento PDF"
        >
          <div className="flex max-h-full min-w-0 w-full max-w-5xl flex-col gap-3 rounded-2xl bg-white p-3 shadow-xl sm:p-5">
            <div className="flex min-w-0 items-center justify-between gap-3">
              <h3 className="min-w-0 break-all text-sm font-bold text-slate-900">
                {preview.filename}
              </h3>
              <button
                type="button"
                onClick={() => setPreview(null)}
                data-testid="hu15-close-document-preview-btn"
                aria-label="Cerrar vista previa"
                className="shrink-0 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cerrar
              </button>
            </div>
            <iframe
              src={preview.url}
              title={preview.filename}
              className="h-[65vh] min-h-0 w-full rounded-lg border border-slate-200"
              data-testid="hu15-document-preview-frame"
            />
            <a
              href={preview.url}
              download={preview.filename}
              data-testid="hu15-download-preview-pdf-btn"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 sm:w-auto sm:self-end"
            >
              <Download className="h-4 w-4" />
              Descargar PDF
            </a>
          </div>
        </div>
      )}

      {canDecide && (
        <div className="flex min-w-0 flex-col gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={() => onDecision(article.id, false)}
            disabled={isSubmitting}
            data-testid={`hu15-request-corrections-btn-${article.id}`}
            className="inline-flex items-center justify-center gap-2 rounded-xl border border-rose-200 bg-white px-4 py-2.5 text-sm font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-60"
          >
            <XCircle className="h-4 w-4" />
            {isSubmitting ? 'Guardando…' : 'Solicitar correcciones'}
          </button>
          <button
            type="button"
            onClick={() => onDecision(article.id, true)}
            disabled={isSubmitting}
            data-testid="hu15-grant-publication-approval-btn"
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <CheckCircle2 className="h-4 w-4" />
            {isSubmitting ? 'Guardando…' : 'Otorgar aval de publicación'}
          </button>
        </div>
      )}
    </article>
  );
};

export const PublicationAvalView = () => {
  const { session } = useAuth();
  const role = session?.activeRole;
  const [rows, setRows] = useState<ApprovalRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadingArticleId, setLoadingArticleId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);

  useEffect(() => {
    if (role !== 'COMITE') return;
    const controller = new AbortController();
    let active = true;

    const load = async () => {
      setError(null);
      try {
        const [{ data }, assignments] = await Promise.all([
          getArticles({}, controller.signal),
          getMyReviewerAssignments(),
        ]);
        const evaluatedArticleIds = new Set(
          assignments.filter((assignment) => assignment.has_evaluated).map((assignment) => assignment.article_id)
        );
        const eligible = data.filter(
          (article) =>
            evaluatedArticleIds.has(article.id) &&
            (article.status === 'AVAL_PRESENTACION' ||
              article.status === 'AVAL_PUBLICACION')
        );
        const loadedRows = await Promise.all(
          eligible.map(async (article) => ({
            article,
            submission: await getFinalSubmission(article.id, controller.signal),
          }))
        );
        if (active) setRows(loadedRows);
      } catch (cause: unknown) {
        if (active && !controller.signal.aborted) {
          setError(getArticleApiErrorMessage(cause));
        }
      } finally {
        if (active) setIsLoading(false);
      }
    };

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [role, refreshKey]);

  const handleDecision = async (articleId: number, isApproved: boolean) => {
    setLoadingArticleId(articleId);
    setError(null);
    setSuccess(null);
    try {
      const result = await submitPublicationAval({
        article_id: articleId,
        is_approved: isApproved,
      });
      setRows((current) =>
        current.map((row) =>
          row.article.id !== articleId
            ? row
            : {
                article: { ...row.article, status: result.article_status },
                submission: {
                  ...row.submission,
                  article_status: result.article_status,
                  publication_approval: {
                    is_approved: result.is_approved,
                    approved_at: result.approved_at,
                    version_id: result.version_id,
                  },
                },
              }
        )
      );
      setSuccess(
        isApproved
          ? 'Se otorgó el aval de publicación.'
          : 'La entrega fue devuelta para solicitar correcciones.'
      );
      setPendingApproval(null);
    } catch (cause: unknown) {
      setError(getArticleApiErrorMessage(cause));
    } finally {
      setLoadingArticleId(null);
    }
  };

  if (role !== 'COMITE') {
    return (
      <p
        className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        data-testid="hu15-role-denied-alert"
        role="alert"
      >
        La gestión del aval de publicación está disponible únicamente para jurados evaluadores del Comité.
      </p>
    );
  }

  return (
    <section className="min-w-0 space-y-6 text-left" data-testid="hu15-publication-aval-view">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-2">
          <span className="symposia-page-eyebrow">
            CONFERENCIA SYMPOSIA 2026 · PUBLICACIÓN
          </span>
          <h1 className="symposia-page-title">
            <Award className="h-7 w-7 shrink-0 text-indigo-600" />
            Aval de publicación
          </h1>
          <p className="symposia-page-description">
            Revisa las entregas finales y la cesión de copyright antes de otorgar el aval de publicación.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setIsLoading(true);
            setRefreshKey((key) => key + 1);
          }}
          disabled={isLoading || loadingArticleId !== null}
          data-testid="hu15-publication-aval-refresh"
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
          Actualizar
        </button>
      </header>

      {success && (
        <p
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
          data-testid="hu15-success-alert"
          role="status"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          {success}
        </p>
      )}

      {error && (
        <p
          className="flex min-w-0 items-start gap-2 break-words rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
          data-testid="hu15-error-alert"
          role="alert"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          {error}
        </p>
      )}

      {isLoading ? (
        <div
          className="animate-pulse rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500"
          data-testid="hu15-publication-aval-loading"
          role="status"
        >
          Cargando artículos para revisión…
        </div>
      ) : !error && rows.length === 0 ? (
        <div
          className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600"
          data-testid="hu15-publication-aval-empty"
          role="status"
        >
          No tienes artículos evaluados con entregas finales disponibles para revisar.
        </div>
      ) : (
        <div className="grid min-w-0 grid-cols-1 gap-4">
          {rows.map((row) => (
            <PublicationApprovalCard
              key={row.article.id}
              {...row}
              isSubmitting={loadingArticleId === row.article.id}
              onDecision={(articleId, isApproved) =>
                setPendingApproval({ articleId, isApproved })
              }
            />
          ))}
        </div>
      )}

      {pendingApproval && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
          data-testid="hu15-approval-confirm-modal"
          role="dialog"
          aria-modal="true"
          aria-labelledby="hu15-approval-confirm-title"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl bg-white p-5 shadow-xl sm:p-6">
            <div>
              <h2
                id="hu15-approval-confirm-title"
                className="text-lg font-bold text-slate-900"
              >
                {pendingApproval.isApproved
                  ? 'Confirmar aval definitivo'
                  : 'Confirmar solicitud de correcciones'}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                {pendingApproval.isApproved
                  ? '¿Confirmas que la versión final y la cesión de copyright cumplen los requisitos para publicación?'
                  : '¿Confirmas que esta entrega debe volver al autor para solicitar correcciones?'}
              </p>
            </div>
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={() => setPendingApproval(null)}
                disabled={loadingArticleId !== null}
                data-testid="hu15-cancel-approval-btn"
                className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={() =>
                  void handleDecision(
                    pendingApproval.articleId,
                    pendingApproval.isApproved
                  )
                }
                disabled={loadingArticleId !== null}
                data-testid="hu15-confirm-approval-btn"
                className="rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {loadingArticleId === pendingApproval.articleId
                  ? 'Guardando…'
                  : 'Confirmar'}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
