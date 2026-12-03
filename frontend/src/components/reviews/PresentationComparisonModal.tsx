import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  LoaderCircle,
  X,
} from 'lucide-react';
import { getArticleApiErrorMessage } from '../../services/articlesApi';
import {
  getArticlePdf,
  getPresentationAvalSummary,
  submitPresentationAval,
} from '../../services/presentationAvalApi';
import { getReviewApiErrorMessage } from '../../services/reviewsService';
import { getStatusBadgeConfig } from '../../types/article';
import type {
  PresentationAvalDecision,
  PresentationAvalSummary,
} from '../../types/presentationAval';

interface PresentationComparisonModalProps {
  articleId: number;
  articleTitle: string;
  thematicLine?: string;
  onClose: () => void;
  onVoteRecorded: (summary: PresentationAvalSummary) => void;
}

interface PdfPaneState {
  url: string | null;
  isLoading: boolean;
  error: string | null;
}

export const PresentationComparisonModal = ({
  articleId,
  articleTitle,
  thematicLine,
  onClose,
  onVoteRecorded,
}: PresentationComparisonModalProps) => {
  const [summary, setSummary] = useState<PresentationAvalSummary | null>(null);
  const [isLoadingSummary, setIsLoadingSummary] = useState(true);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const [initialPdf, setInitialPdf] = useState<PdfPaneState>({
    url: null,
    isLoading: false,
    error: null,
  });
  const [correctedPdf, setCorrectedPdf] = useState<PdfPaneState>({
    url: null,
    isLoading: false,
    error: null,
  });

  const [decision, setDecision] = useState<PresentationAvalDecision | null>(null);
  const [comments, setComments] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setIsLoadingSummary(true);
    setSummaryError(null);

    getPresentationAvalSummary(articleId, controller.signal)
      .then((data) => {
        if (active) setSummary(data);
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setSummaryError(getArticleApiErrorMessage(error));
        }
      })
      .finally(() => {
        if (active) setIsLoadingSummary(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [articleId]);

  const initialVersionNumber = summary?.initial_version?.version_number ?? null;
  const correctedVersionNumber = summary?.corrected_version?.version_number ?? null;

  useEffect(() => {
    if (initialVersionNumber === null) {
      setInitialPdf({ url: null, isLoading: false, error: null });
      return;
    }
    const controller = new AbortController();
    let active = true;
    let objectUrl: string | null = null;
    setInitialPdf({ url: null, isLoading: true, error: null });

    getArticlePdf(articleId, controller.signal, initialVersionNumber)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setInitialPdf({ url: objectUrl, isLoading: false, error: null });
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setInitialPdf({
            url: null,
            isLoading: false,
            error: getArticleApiErrorMessage(error),
          });
        }
      });

    return () => {
      active = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [articleId, initialVersionNumber]);

  useEffect(() => {
    if (correctedVersionNumber === null) {
      setCorrectedPdf({ url: null, isLoading: false, error: null });
      return;
    }
    const controller = new AbortController();
    let active = true;
    let objectUrl: string | null = null;
    setCorrectedPdf({ url: null, isLoading: true, error: null });

    getArticlePdf(articleId, controller.signal, correctedVersionNumber)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setCorrectedPdf({ url: objectUrl, isLoading: false, error: null });
      })
      .catch((error: unknown) => {
        if (active && !controller.signal.aborted) {
          setCorrectedPdf({
            url: null,
            isLoading: false,
            error: getArticleApiErrorMessage(error),
          });
        }
      });

    return () => {
      active = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [articleId, correctedVersionNumber]);

  useEffect(() => {
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !isSubmitting) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isSubmitting, onClose]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const trimmedComments = comments.trim();
    if (!decision || !trimmedComments || isSubmitting || !summary?.has_corrected_version) return;

    setIsSubmitting(true);
    setSubmitError(null);
    setSuccessMessage(null);
    try {
      await submitPresentationAval({
        article_id: articleId,
        decision,
        comments: trimmedComments,
      });
      const updatedSummary = await getPresentationAvalSummary(articleId);
      setSummary(updatedSummary);
      onVoteRecorded(updatedSummary);
      setSuccessMessage(
        updatedSummary.article_status === 'AVAL_PRESENTACION'
          ? 'Tu voto se registró y el artículo alcanzó el aval para presentación.'
          : 'Tu voto de aval para presentación se registró correctamente.'
      );
    } catch (error: unknown) {
      setSubmitError(getReviewApiErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  const badge = summary ? getStatusBadgeConfig(summary.article_status) : null;
  const BadgeIcon = badge?.icon;
  const totalReviewers = summary?.total_reviewers || 3;
  const alreadyVoted = Boolean(summary?.my_approval);
  const canVote = Boolean(
    summary &&
      summary.is_enabled &&
      summary.has_corrected_version &&
      !alreadyVoted &&
      (summary.article_status === 'ACEPTADO' ||
        summary.article_status === 'AVAL_PRESENTACION')
  );
  const isFormValid = Boolean(decision && comments.trim().length > 0);

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center overflow-y-auto bg-slate-900/60 p-3 backdrop-blur-sm sm:p-5"
      data-testid="hu14-comparison-modal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="hu14-comparison-title"
    >
      <div className="my-auto flex max-h-[94vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 bg-slate-50/70 p-4 sm:p-6">
          <div className="min-w-0 space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
              Comparativa y aval para presentación
            </p>
            <h2
              id="hu14-comparison-title"
              className="break-words text-lg font-bold text-slate-900 sm:text-xl"
            >
              {summary?.article_title ?? articleTitle}
            </h2>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
              {thematicLine && <span>{thematicLine}</span>}
              {badge && BadgeIcon && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                >
                  <BadgeIcon className="h-3 w-3" aria-hidden="true" />
                  {badge.label}
                </span>
              )}
              {summary && (
                <span
                  className="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700"
                  data-testid="hu14-aval-progress"
                >
                  {summary.approved_count} de {totalReviewers} jurados han otorgado aval
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label="Cerrar panel comparativo"
            className="shrink-0 rounded-lg p-2 text-slate-400 transition hover:bg-slate-200 hover:text-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </header>

        <div className="min-h-0 space-y-6 overflow-y-auto p-4 text-left sm:p-6">
          {isLoadingSummary ? (
            <p className="text-sm text-slate-500" role="status">
              Cargando comparativa de manuscritos…
            </p>
          ) : summaryError ? (
            <p
              className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
              data-testid="hu14-error-alert"
              role="alert"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              {summaryError}
            </p>
          ) : summary ? (
            <>
              <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
                {/* Columna izquierda: Versión inicial evaluada */}
                <section
                  className="flex min-w-0 flex-col gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                  data-testid="hu14-pdf-initial-viewer"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-600">
                      <FileText className="h-4 w-4 text-slate-500" />
                      Versión inicial evaluada
                      {initialVersionNumber !== null && ` (v${initialVersionNumber})`}
                    </h3>
                    {initialPdf.url && initialVersionNumber !== null && (
                      <div className="flex items-center gap-2">
                        <a
                          href={initialPdf.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800 hover:underline"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          Pestaña
                        </a>
                        <a
                          href={initialPdf.url}
                          download={`article-${articleId}-v${initialVersionNumber}.pdf`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900 hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Descargar
                        </a>
                      </div>
                    )}
                  </div>

                  {initialPdf.isLoading ? (
                    <div className="flex h-80 items-center justify-center rounded-lg border border-slate-200 bg-white text-xs text-slate-500">
                      Cargando PDF inicial…
                    </div>
                  ) : initialPdf.error ? (
                    <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800" role="alert">
                      {initialPdf.error}
                    </p>
                  ) : initialPdf.url ? (
                    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                      <object
                        data={initialPdf.url}
                        type="application/pdf"
                        className="h-80 w-full sm:h-[420px]"
                        aria-label={`Versión inicial evaluada del artículo ${articleId}`}
                      >
                        <iframe
                          src={initialPdf.url}
                          title={`Versión inicial evaluada v${initialVersionNumber}`}
                          className="h-80 w-full sm:h-[420px]"
                        />
                      </object>
                    </div>
                  ) : (
                    <div className="flex h-80 items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white p-4 text-center text-xs text-slate-500">
                      No se encontró una versión inicial registrada.
                    </div>
                  )}
                </section>

                {/* Columna derecha: Versión corregida para presentación */}
                <section
                  className="flex min-w-0 flex-col gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                  data-testid="hu14-pdf-corrected-viewer"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-indigo-700">
                      <FileText className="h-4 w-4 text-indigo-600" />
                      Versión corregida para presentación
                      {correctedVersionNumber !== null && ` (v${correctedVersionNumber})`}
                    </h3>
                    {correctedPdf.url && correctedVersionNumber !== null && (
                      <div className="flex items-center gap-2">
                        <a
                          href={correctedPdf.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800 hover:underline"
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                          Pestaña
                        </a>
                        <a
                          href={correctedPdf.url}
                          download={`article-${articleId}-v${correctedVersionNumber}-correction.pdf`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900 hover:underline"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Descargar
                        </a>
                      </div>
                    )}
                  </div>

                  {!summary.has_corrected_version ? (
                    <div
                      className="flex h-80 flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-amber-300 bg-amber-50/70 p-6 text-center text-sm text-amber-900"
                      role="status"
                    >
                      <AlertCircle className="h-6 w-6 text-amber-600" />
                      <p className="font-semibold">Versión corregida pendiente</p>
                      <p className="max-w-xs text-xs text-amber-800">
                        El autor aún no ha cargado la versión corregida para presentación. El
                        formulario de aval se habilitará en cuanto se suba.
                      </p>
                    </div>
                  ) : correctedPdf.isLoading ? (
                    <div className="flex h-80 items-center justify-center rounded-lg border border-slate-200 bg-white text-xs text-slate-500">
                      Cargando PDF corregido…
                    </div>
                  ) : correctedPdf.error ? (
                    <p className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800" role="alert">
                      {correctedPdf.error}
                    </p>
                  ) : correctedPdf.url ? (
                    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                      <object
                        data={correctedPdf.url}
                        type="application/pdf"
                        className="h-80 w-full sm:h-[420px]"
                        aria-label={`Versión corregida del artículo ${articleId}`}
                      >
                        <iframe
                          src={correctedPdf.url}
                          title={`Versión corregida v${correctedVersionNumber}`}
                          className="h-80 w-full sm:h-[420px]"
                        />
                      </object>
                    </div>
                  ) : null}
                </section>
              </div>

              {submitError && (
                <p
                  className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
                  data-testid="hu14-error-alert"
                  role="alert"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  {submitError}
                </p>
              )}

              {successMessage && (
                <p
                  className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
                  data-testid="hu14-success-alert"
                  role="status"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  {successMessage}
                </p>
              )}

              {alreadyVoted && summary.my_approval ? (
                <section className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-slate-800">
                      Tu voto de aval ya fue registrado
                    </h3>
                    <span
                      className={`inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${
                        summary.my_approval.decision === 'AVALADO'
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : 'border-rose-200 bg-rose-50 text-rose-800'
                      }`}
                      data-testid="hu14-already-voted-badge"
                    >
                      {summary.my_approval.decision === 'AVALADO'
                        ? 'Aval otorgado'
                        : 'No avalado / Ajustes solicitados'}
                    </span>
                  </div>
                  <p className="break-words text-sm text-slate-700">
                    {summary.my_approval.comments}
                  </p>
                </section>
              ) : (
                <form className="space-y-4 border-t border-slate-100 pt-4" onSubmit={handleSubmit} noValidate>
                  <label className="block space-y-1.5">
                    <span className="block text-xs font-semibold text-slate-700">
                      Observaciones técnicas sobre la versión corregida
                    </span>
                    <textarea
                      rows={4}
                      value={comments}
                      onChange={(event) => setComments(event.target.value)}
                      disabled={!canVote || isSubmitting}
                      data-testid="hu14-comments-textarea"
                      className="w-full min-w-0 resize-y rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-100 disabled:text-slate-500"
                      placeholder="Indica si el autor atendió adecuadamente las observaciones del comité..."
                    />
                  </label>

                  <fieldset className="space-y-2" disabled={!canVote || isSubmitting}>
                    <legend className="text-xs font-semibold text-slate-700">
                      Decisión individual de aval para presentación
                    </legend>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <button
                        type="button"
                        aria-pressed={decision === 'AVALADO'}
                        data-testid="hu14-vote-avalado-btn"
                        onClick={() => setDecision('AVALADO')}
                        className={`rounded-xl border px-4 py-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-50 ${
                          decision === 'AVALADO'
                            ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                            : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                        }`}
                      >
                        Otorgar aval
                      </button>
                      <button
                        type="button"
                        aria-pressed={decision === 'NO_AVALADO'}
                        data-testid="hu14-vote-no-avalado-btn"
                        onClick={() => setDecision('NO_AVALADO')}
                        className={`rounded-xl border px-4 py-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-50 ${
                          decision === 'NO_AVALADO'
                            ? 'border-rose-300 bg-rose-50 text-rose-800'
                            : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                        }`}
                      >
                        No avalar / Solicitar ajustes
                      </button>
                    </div>
                  </fieldset>

                  <div className="flex flex-col-reverse gap-2 border-t border-slate-100 pt-4 sm:flex-row sm:justify-end">
                    <button
                      type="button"
                      onClick={onClose}
                      disabled={isSubmitting}
                      className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Cerrar
                    </button>
                    <button
                      type="submit"
                      disabled={!canVote || isSubmitting || !isFormValid}
                      data-testid="hu14-submit-aval-btn"
                      className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                    >
                      {isSubmitting && <LoaderCircle className="h-4 w-4 animate-spin" />}
                      {isSubmitting ? 'Registrando aval…' : 'Confirmar decisión de aval'}
                    </button>
                  </div>
                </form>
              )}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
};
