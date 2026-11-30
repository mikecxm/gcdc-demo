import { useEffect, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { AlertCircle, CheckCircle2, Download, FileUp, RefreshCw } from 'lucide-react';
import { useAuth } from '../../context/SessionContext';
import { getArticleApiErrorMessage, getArticles } from '../../services/articlesApi';
import {
  getFinalSubmission,
  getFinalSubmissionPdf,
  submitFinalSubmission,
} from '../../services/finalSubmissionApi';
import { getStatusBadgeConfig } from '../../types/article';
import type { Article } from '../../types/article';
import type {
  FinalSubmissionResponse,
  FinalSubmissionStatus,
} from '../../types/finalSubmission';

const MAX_PDF_SIZE = 10 * 1024 * 1024;
const pdfFileSchema = z
  .custom<File>(
    (value) => typeof File !== 'undefined' && value instanceof File,
    'Selecciona un archivo PDF.'
  )
  .refine((file) => file.size <= MAX_PDF_SIZE, 'El PDF no puede superar 10 MB.')
  .refine((file) => file.name.toLowerCase().endsWith('.pdf'), 'El archivo debe tener extensión .pdf.')
  .refine((file) => file.type === 'application/pdf', 'El archivo debe ser application/pdf.')
  .refine(
    async (file) => (await file.slice(0, 5).text()) === '%PDF-',
    'El archivo no es un PDF válido.'
  );

const finalSubmissionSchema = z.object({
  final_pdf: pdfFileSchema,
  copyright_pdf: pdfFileSchema,
});

type FinalSubmissionFormValues = z.infer<typeof finalSubmissionSchema>;

interface SubmissionRow {
  article: Article;
  submission: FinalSubmissionStatus;
}

interface FinalSubmissionCardProps extends SubmissionRow {
  onUploaded: (articleId: number, result: FinalSubmissionResponse) => void;
}

const getBogotaToday = (): string =>
  new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());

const isValidDate = (value: string | null): value is string =>
  Boolean(value && /^\d{4}-\d{2}-\d{2}$/.test(value));

const isDateReached = (date: string | null): boolean =>
  isValidDate(date) && getBogotaToday() >= date;

const isDeadlineExpired = (deadline: string | null): boolean =>
  isValidDate(deadline) && getBogotaToday() > deadline;

const isPublicationWindowInvalid = (
  availableFrom: string | null,
  deadline: string | null
): boolean => isValidDate(availableFrom) && isValidDate(deadline) && availableFrom > deadline;

const formatDate = (value: string | null): string => {
  if (!value) return 'Sin fecha límite configurada';
  const date = new Date(`${value.slice(0, 10)}T12:00:00`);
  return Number.isNaN(date.getTime())
    ? 'Fecha no disponible'
    : date.toLocaleDateString('es-CO', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        timeZone: 'America/Bogota',
      });
};

const downloadBlob = (blob: Blob, filename: string) => {
  const url = URL.createObjectURL(blob);
  const link = window.document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const FinalSubmissionCard = ({
  article,
  submission,
  onUploaded,
}: FinalSubmissionCardProps) => {
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<'final' | 'copyright' | null>(null);
  const hasPublicationWindow =
    isValidDate(submission.publication_available_from) &&
    isValidDate(submission.publication_version_deadline);
  const publicationNotStarted =
    hasPublicationWindow && !isDateReached(submission.publication_available_from);
  const deadlineExpired = isDeadlineExpired(submission.publication_version_deadline);
  const invalidPublicationWindow = isPublicationWindowInvalid(
    submission.publication_available_from,
    submission.publication_version_deadline
  );
  const canUpload =
    submission.article_status === 'AVAL_PRESENTACION' &&
    hasPublicationWindow &&
    !publicationNotStarted &&
    !deadlineExpired &&
    !invalidPublicationWindow;
  const articleStatusLabel = getStatusBadgeConfig(submission.article_status).label;
  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting, isValid },
  } = useForm<FinalSubmissionFormValues>({
    resolver: zodResolver(finalSubmissionSchema),
    mode: 'onChange',
  });

  const onSubmit = async (values: FinalSubmissionFormValues) => {
    setUploadError(null);
    try {
      const result = await submitFinalSubmission(
        article.id,
        values.final_pdf,
        values.copyright_pdf
      );
      onUploaded(article.id, result);
    } catch (error: unknown) {
      setUploadError(getArticleApiErrorMessage(error));
    }
  };

  const handleDownload = async (documentType: 'final' | 'copyright') => {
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
      downloadBlob(
        blob,
        `article-${article.id}-v${submission.version.version_number}-${suffix}.pdf`
      );
    } catch (error: unknown) {
      setDownloadError(getArticleApiErrorMessage(error));
    } finally {
      setDownloading(null);
    }
  };

  return (
    <article
      className="min-w-0 space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
      data-testid={`hu15-final-submission-card-${article.id}`}
    >
      <header className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h2 className="break-words text-base font-bold text-slate-900">{article.title}</h2>
          <p className="mt-1 break-words text-sm text-slate-500">
            Línea temática: {article.thematic_line}
          </p>
        </div>
        <span
          className="inline-flex w-fit shrink-0 rounded-full border border-violet-200 bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-800"
          data-testid={`hu15-final-submission-status-${article.id}`}
        >
          {articleStatusLabel}
        </span>
      </header>

      <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
        <p>
          <span className="font-semibold">Fecha límite de entrega: </span>
          {formatDate(submission.publication_version_deadline)}
        </p>
        {submission.version && (
          <p className="mt-1">
            <span className="font-semibold">Versión final: </span>
            {submission.version.version_number}
          </p>
        )}
      </div>

      {submission.has_final_submission && submission.version && (
        <div className="flex min-w-0 flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={() => void handleDownload('final')}
            disabled={downloading !== null}
            data-testid={`hu15-final-pdf-download-${article.id}`}
            className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <Download className="h-4 w-4 shrink-0" />
            {downloading === 'final' ? 'Descargando…' : 'Descargar PDF final'}
          </button>
          <button
            type="button"
            onClick={() => void handleDownload('copyright')}
            disabled={downloading !== null}
            data-testid={`hu15-copyright-pdf-download-${article.id}`}
            className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <Download className="h-4 w-4 shrink-0" />
            {downloading === 'copyright' ? 'Descargando…' : 'Descargar cesión'}
          </button>
        </div>
      )}

      {downloadError && (
        <p
          className="break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          data-testid={`hu15-download-error-${article.id}`}
          role="alert"
        >
          {downloadError}
        </p>
      )}

      {deadlineExpired && submission.article_status === 'AVAL_PRESENTACION' && (
        <p
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          data-testid={`hu15-deadline-alert-${article.id}`}
          role="alert"
        >
          El plazo para entregar la versión final y la cesión de copyright ya venció.
        </p>
      )}

      {submission.article_status !== 'AVAL_PRESENTACION' &&
        submission.article_status !== 'AVAL_PUBLICACION' && (
          <p
            className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
            data-testid={`hu15-presentation-approval-required-${article.id}`}
            role="status"
          >
            La carga está bloqueada: el artículo todavía no cuenta con aval de presentación.
          </p>
        )}

      {submission.article_status === 'AVAL_PRESENTACION' && !hasPublicationWindow && (
        <p
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          data-testid={`hu15-publication-window-not-configured-${article.id}`}
          role="alert"
        >
          La carga está bloqueada porque la conferencia no tiene configuradas las fechas de
          habilitación y vencimiento de la entrega final.
        </p>
      )}

      {submission.article_status === 'AVAL_PRESENTACION' &&
        publicationNotStarted &&
        submission.publication_available_from && (
          <p
            className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
            data-testid={`hu15-publication-window-alert-${article.id}`}
            role="status"
          >
            La carga se habilitará después de finalizar la conferencia, a partir del{' '}
            {formatDate(submission.publication_available_from)}.
          </p>
        )}

      {submission.article_status === 'AVAL_PRESENTACION' && invalidPublicationWindow && (
        <p
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          data-testid={`hu15-publication-window-invalid-${article.id}`}
          role="alert"
        >
          La carga está bloqueada porque la fecha de habilitación es posterior a la fecha límite.
        </p>
      )}

      {canUpload ? (
        <form
          className="space-y-4 border-t border-slate-100 pt-4"
          onSubmit={handleSubmit(onSubmit)}
          noValidate
          data-testid="hu15-final-submission-form"
        >
          <div>
            <h3 className="text-sm font-bold text-slate-800">
              {submission.has_final_submission ? 'Reemplazar entrega final' : 'Cargar entrega final'}
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Selecciona el PDF definitivo del artículo y el documento de cesión de copyright.
              Cada archivo debe ser un PDF válido de máximo 10 MB.
            </p>
          </div>

          <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2">
            {(
              [
                ['final_pdf', 'PDF final del artículo', 'hu15-final-pdf-input'],
                ['copyright_pdf', 'PDF de cesión de copyright', 'hu15-copyright-pdf-input'],
              ] as const
            ).map(([name, label, testId]) => (
              <Controller
                key={name}
                control={control}
                name={name}
                render={({ field }) => {
                  const fieldError = errors[name]?.message;
                  return (
                    <label className="min-w-0 space-y-2">
                      <span className="block text-xs font-semibold text-slate-700">{label}</span>
                      <span className="flex min-w-0 items-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3">
                        <FileUp className="h-5 w-5 shrink-0 text-indigo-600" />
                        <input
                          ref={field.ref}
                          name={field.name}
                          type="file"
                          accept=".pdf,application/pdf"
                          onBlur={field.onBlur}
                          onChange={(event) => field.onChange(event.target.files?.[0] ?? undefined)}
                          data-testid={testId}
                          aria-invalid={Boolean(fieldError)}
                          className="min-w-0 w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700"
                        />
                      </span>
                      {fieldError && (
                        <span
                          className="block text-xs text-rose-700"
                          data-testid={`${testId}-error`}
                          role="alert"
                        >
                          {fieldError}
                        </span>
                      )}
                    </label>
                  );
                }}
              />
            ))}
          </div>

          {uploadError && (
            <p
              className="break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
              data-testid={`hu15-upload-error-${article.id}`}
              role="alert"
            >
              {uploadError}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting || !isValid}
            data-testid="hu15-submit-final-docs-btn"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300 sm:w-auto"
          >
            <FileUp className="h-4 w-4" />
            {isSubmitting ? 'Subiendo documentos…' : 'Confirmar entrega final'}
          </button>
        </form>
      ) : submission.article_status === 'AVAL_PUBLICACION' ? (
        <p
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
          data-testid={`hu15-publication-approved-${article.id}`}
          role="status"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          La entrega final ya cuenta con aval de publicación.
        </p>
      ) : null}
    </article>
  );
};

export const FinalSubmissionView = () => {
  const { session } = useAuth();
  const role = session?.activeRole;
  const [rows, setRows] = useState<SubmissionRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    if (role !== 'AUTOR') return;
    const controller = new AbortController();
    let active = true;

    const load = async () => {
      setError(null);
      try {
        const { data } = await getArticles({}, controller.signal);
        const loadedRows = await Promise.all(
          data.map(async (article) => ({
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

  const handleUploaded = (articleId: number, result: FinalSubmissionResponse) => {
    setRows((current) =>
      current.map((row) =>
        row.article.id !== articleId
          ? row
          : {
              article: { ...row.article, status: result.article_status },
              submission: {
                ...row.submission,
                ...result,
                has_final_submission: true,
                publication_approval: row.submission.publication_approval,
              },
            }
      )
    );
    setSuccess('La versión final y el documento de cesión se cargaron correctamente.');
  };

  if (role !== 'AUTOR') {
    return (
      <p
        className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        data-testid="hu15-role-denied-alert"
        role="alert"
      >
        La entrega final está disponible únicamente para autores.
      </p>
    );
  }

  return (
    <section className="min-w-0 space-y-6 text-left" data-testid="hu15-final-submission-view">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-2">
          <span className="symposia-page-eyebrow">
            CONFERENCIA SYMPOSIA 2026 · PUBLICACIÓN
          </span>
          <h1 className="symposia-page-title">
            <FileUp className="h-7 w-7 shrink-0 text-indigo-600" />
            Entrega final
          </h1>
          <p className="symposia-page-description">
            Carga la versión definitiva del artículo y la cesión de copyright cuando tenga aval
            para presentación.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setIsLoading(true);
            setRefreshKey((key) => key + 1);
          }}
          disabled={isLoading}
          data-testid="hu15-final-submission-refresh"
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
          data-testid="hu15-final-submission-loading"
          role="status"
        >
          Cargando tus artículos…
        </div>
      ) : !error && rows.length === 0 ? (
        <div
          className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600"
          data-testid="hu15-final-submission-empty"
          role="status"
        >
          No tienes artículos con aval para presentación o publicación pendientes de consultar.
        </div>
      ) : (
        <div className="grid min-w-0 grid-cols-1 gap-4">
          {rows.map((row) => (
            <FinalSubmissionCard
              key={row.article.id}
              {...row}
              onUploaded={handleUploaded}
            />
          ))}
        </div>
      )}
    </section>
  );
};
