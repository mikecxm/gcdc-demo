import { useEffect, useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  RefreshCw,
} from 'lucide-react';
import { useAuth } from '../../context/SessionContext';
import { getArticleApiErrorMessage, getArticles } from '../../services/articlesApi';
import {
  getArticlePdf,
  getPresentationAvalSummary,
  submitArticleCorrection,
} from '../../services/presentationAvalApi';
import { getStatusBadgeConfig } from '../../types/article';
import type { Article } from '../../types/article';
import type { PresentationAvalSummary } from '../../types/presentationAval';

const MAX_PDF_SIZE = 10 * 1024 * 1024;

const correctionPdfSchema = z.object({
  pdf: z
    .custom<File>(
      (value) => typeof File !== 'undefined' && value instanceof File,
      'Selecciona un archivo PDF.'
    )
    .refine((file) => file.size <= MAX_PDF_SIZE, 'El PDF no puede superar 10 MB.')
    .refine(
      (file) => file.name.toLowerCase().endsWith('.pdf'),
      'El archivo debe tener extensión .pdf.'
    )
    .refine(
      (file) => file.type === 'application/pdf',
      'El archivo debe ser application/pdf.'
    )
    .refine(
      async (file) => (await file.slice(0, 5).text()) === '%PDF-',
      'El archivo no es un PDF válido.'
    ),
});

type CorrectionFormValues = z.infer<typeof correctionPdfSchema>;

interface CorrectionRow {
  article: Article;
  summary: PresentationAvalSummary;
}

const getBogotaToday = (): string =>
  new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());

const isDeadlineExpiredClient = (deadline: string | null): boolean =>
  Boolean(deadline && /^\d{4}-\d{2}-\d{2}$/.test(deadline.slice(0, 10)) && getBogotaToday() > deadline.slice(0, 10));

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

interface CorrectedSubmissionCardProps {
  article: Article;
  summary: PresentationAvalSummary;
  onUploaded: (articleId: number, updatedSummary: PresentationAvalSummary) => void;
  compact?: boolean;
}

export const CorrectedSubmissionCard = ({
  article,
  summary,
  onUploaded,
  compact = false,
}: CorrectedSubmissionCardProps) => {
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [fileActionError, setFileActionError] = useState<string | null>(null);
  const [isLoadingFile, setIsLoadingFile] = useState(false);
  const [preview, setPreview] = useState<{ url: string; filename: string } | null>(null);

  const deadlineExpired =
    summary.is_deadline_expired || isDeadlineExpiredClient(summary.presentation_version_deadline);
  const canUpload =
    summary.is_enabled &&
    summary.article_status === 'ACEPTADO' &&
    Boolean(summary.presentation_version_deadline) &&
    !deadlineExpired;

  const badge = getStatusBadgeConfig(summary.article_status);
  const BadgeIcon = badge.icon;
  const totalReviewers = summary.total_reviewers || 3;

  const {
    control,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting, isValid },
  } = useForm<CorrectionFormValues>({
    resolver: zodResolver(correctionPdfSchema),
    mode: 'onChange',
  });

  useEffect(() => {
    if (!preview) return;
    return () => URL.revokeObjectURL(preview.url);
  }, [preview]);

  const onSubmit = async (values: CorrectionFormValues) => {
    setUploadError(null);
    try {
      await submitArticleCorrection(article.id, values.pdf);
      const updated = await getPresentationAvalSummary(article.id);
      reset();
      onUploaded(article.id, updated);
    } catch (error: unknown) {
      setUploadError(getArticleApiErrorMessage(error));
    }
  };

  const handleOpenOrDownload = async (mode: 'preview' | 'download') => {
    if (!summary.corrected_version) return;
    setFileActionError(null);
    setIsLoadingFile(true);
    try {
      const versionNumber = summary.corrected_version.version_number;
      const blob = await getArticlePdf(article.id, undefined, versionNumber);
      const filename = `article-${article.id}-v${versionNumber}-correction.pdf`;
      if (mode === 'download') {
        downloadBlob(blob, filename);
      } else {
        setPreview({ url: URL.createObjectURL(blob), filename });
      }
    } catch (error: unknown) {
      setFileActionError(getArticleApiErrorMessage(error));
    } finally {
      setIsLoadingFile(false);
    }
  };

  const pdfFieldError = errors.pdf?.message;

  return (
    <article
      className={
        compact
          ? 'min-w-0 space-y-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4'
          : 'min-w-0 space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6'
      }
      data-testid={`hu14-correction-card-${article.id}`}
    >
      <header className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h2 className="break-words text-base font-bold text-slate-900">
            {compact ? 'Versión corregida para presentación (HU-14)' : article.title}
          </h2>
          {!compact && (
            <p className="mt-1 break-words text-sm text-slate-500">
              Línea temática: {article.thematic_line}
            </p>
          )}
        </div>
        <span
          className={`inline-flex w-fit shrink-0 items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
          data-testid={`hu14-status-badge-${article.id}`}
        >
          <BadgeIcon className="h-3.5 w-3.5" aria-hidden="true" />
          {badge.label}
        </span>
      </header>

      <div className="space-y-1.5 rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
        <p>
          <span className="font-semibold">Fecha límite de versión corregida: </span>
          {formatDate(summary.presentation_version_deadline)}
        </p>
        <p data-testid={`hu14-aval-progress-${article.id}`}>
          <span className="font-semibold">Progreso de aval: </span>
          {summary.approved_count} de {totalReviewers} jurados han otorgado aval
        </p>
        {summary.corrected_version && (
          <p>
            <span className="font-semibold">Última versión corregida: </span>
            Versión {summary.corrected_version.version_number}
          </p>
        )}
      </div>

      {summary.has_corrected_version && summary.corrected_version && (
        <div className="flex min-w-0 flex-col gap-2 sm:flex-row">
          <button
            type="button"
            onClick={() => void handleOpenOrDownload('preview')}
            disabled={isLoadingFile}
            className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <FileText className="h-4 w-4 shrink-0" />
            {isLoadingFile ? 'Abriendo…' : 'Previsualizar PDF corregido'}
          </button>
          <button
            type="button"
            onClick={() => void handleOpenOrDownload('download')}
            disabled={isLoadingFile}
            className="inline-flex min-w-0 flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <Download className="h-4 w-4 shrink-0" />
            {isLoadingFile ? 'Descargando…' : 'Descargar PDF corregido'}
          </button>
        </div>
      )}

      {fileActionError && (
        <p
          className="break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          data-testid="hu14-error-alert"
          role="alert"
        >
          {fileActionError}
        </p>
      )}

      {deadlineExpired && summary.article_status === 'ACEPTADO' && (
        <p
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          data-testid="hu14-error-alert"
          role="alert"
        >
          El plazo de entrega de la versión corregida para presentación ya venció.
        </p>
      )}

      {!summary.presentation_version_deadline && summary.article_status === 'ACEPTADO' && (
        <p
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          data-testid="hu14-error-alert"
          role="alert"
        >
          La carga está bloqueada porque no hay una fecha límite configurada en la conferencia.
        </p>
      )}

      {canUpload ? (
        <form
          className="space-y-4 border-t border-slate-100 pt-4"
          onSubmit={handleSubmit(onSubmit)}
          noValidate
        >
          <div>
            <h3 className="text-sm font-bold text-slate-800">
              {summary.has_corrected_version
                ? 'Subir nueva versión corregida'
                : 'Subir versión corregida para presentación'}
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Adjunta tu manuscrito corregido atendiendo las observaciones de los jurados. Debe ser
              un archivo PDF válido de máximo 10 MB.
            </p>
          </div>

          <Controller
            control={control}
            name="pdf"
            render={({ field }) => (
              <label className="block min-w-0 space-y-2">
                <span className="block text-xs font-semibold text-slate-700">
                  PDF corregido para presentación
                </span>
                <span className="flex min-w-0 items-center gap-2 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-3">
                  <FileUp className="h-5 w-5 shrink-0 text-indigo-600" />
                  <input
                    ref={field.ref}
                    name={field.name}
                    type="file"
                    accept=".pdf,application/pdf"
                    onBlur={field.onBlur}
                    onChange={(event) => field.onChange(event.target.files?.[0] ?? undefined)}
                    data-testid={`hu14-correction-pdf-input-${article.id}`}
                    aria-invalid={Boolean(pdfFieldError)}
                    className="min-w-0 w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-indigo-700"
                  />
                </span>
                {pdfFieldError && (
                  <p
                    className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
                    data-testid="hu14-error-alert"
                    role="alert"
                  >
                    {pdfFieldError}
                  </p>
                )}
              </label>
            )}
          />

          {uploadError && (
            <p
              className="break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
              data-testid="hu14-error-alert"
              role="alert"
            >
              {uploadError}
            </p>
          )}

          <button
            type="submit"
            disabled={isSubmitting || !isValid}
            data-testid={`hu14-submit-correction-btn-${article.id}`}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300 sm:w-auto"
          >
            <FileUp className="h-4 w-4" />
            {isSubmitting ? 'Subiendo versión corregida…' : 'Enviar versión corregida'}
          </button>
        </form>
      ) : summary.article_status === 'AVAL_PRESENTACION' ? (
        <p
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
          role="status"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          Tu artículo ya obtuvo el aval para presentación por parte del comité evaluador.
        </p>
      ) : null}

      {preview && (
        <div
          className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/60 p-3 sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-label="Vista previa del PDF corregido"
        >
          <div className="flex max-h-full min-w-0 w-full max-w-5xl flex-col gap-3 rounded-2xl bg-white p-3 shadow-xl sm:p-5">
            <div className="flex min-w-0 items-center justify-between gap-3">
              <h3 className="min-w-0 break-all text-sm font-bold text-slate-900">
                {preview.filename}
              </h3>
              <button
                type="button"
                onClick={() => setPreview(null)}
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
            />
            <div className="flex flex-wrap justify-end gap-2">
              <a
                href={preview.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                <ExternalLink className="h-4 w-4" />
                Abrir en nueva pestaña
              </a>
              <a
                href={preview.url}
                download={preview.filename}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                <Download className="h-4 w-4" />
                Descargar PDF
              </a>
            </div>
          </div>
        </div>
      )}
    </article>
  );
};

interface ArticleCorrectionDetailSectionProps {
  article: Article;
  onCorrectionUploaded?: (summary: PresentationAvalSummary) => void;
}

export const ArticleCorrectionDetailSection = ({
  article,
  onCorrectionUploaded,
}: ArticleCorrectionDetailSectionProps) => {
  const [summary, setSummary] = useState<PresentationAvalSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setIsLoading(true);
    setError(null);
    getPresentationAvalSummary(article.id, controller.signal)
      .then((data) => {
        if (active) setSummary(data);
      })
      .catch((cause: unknown) => {
        if (active && !controller.signal.aborted) {
          setError(getArticleApiErrorMessage(cause));
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [article.id]);

  if (isLoading) {
    return (
      <p className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500" role="status">
        Cargando estado de versión corregida…
      </p>
    );
  }

  if (error || !summary) {
    return (
      <p
        className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
        data-testid="hu14-error-alert"
        role="alert"
      >
        {error ?? 'No se pudo cargar el estado de la versión corregida.'}
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {success && (
        <p
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800"
          data-testid="hu14-success-alert"
          role="status"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          {success}
        </p>
      )}
      <CorrectedSubmissionCard
        article={article}
        summary={summary}
        compact
        onUploaded={(_articleId, updatedSummary) => {
          setSummary(updatedSummary);
          setSuccess('La versión corregida se cargó correctamente y quedó disponible para aval.');
          onCorrectionUploaded?.(updatedSummary);
        }}
      />
    </div>
  );
};

export const CorrectedSubmissionView = () => {
  const { session } = useAuth();
  const role = session?.activeRole;
  const [rows, setRows] = useState<CorrectionRow[]>([]);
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
        const eligible = data.filter(
          (article) =>
            article.status === 'ACEPTADO' || article.status === 'AVAL_PRESENTACION'
        );
        const loadedRows = await Promise.all(
          eligible.map(async (article) => ({
            article,
            summary: await getPresentationAvalSummary(article.id, controller.signal),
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

  const handleUploaded = (articleId: number, updatedSummary: PresentationAvalSummary) => {
    setRows((current) =>
      current.map((row) =>
        row.article.id !== articleId
          ? row
          : {
              article: { ...row.article, status: updatedSummary.article_status },
              summary: updatedSummary,
            }
      )
    );
    setSuccess('La versión corregida se cargó correctamente y quedó disponible para revisión de aval.');
  };

  if (role !== 'AUTOR') {
    return (
      <p
        className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        data-testid="hu14-error-alert"
        role="alert"
      >
        La carga de versión corregida está disponible únicamente para autores.
      </p>
    );
  }

  return (
    <section className="min-w-0 space-y-6 text-left" data-testid="hu14-correction-view">
      <header className="flex flex-col gap-4 border-b border-slate-200 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-2">
          <span className="symposia-page-eyebrow">
            CONFERENCIA SYMPOSIA 2026 · PRESENTACIÓN
          </span>
          <h1 className="symposia-page-title">
            <FileUp className="h-7 w-7 shrink-0 text-indigo-600" />
            Versión corregida
          </h1>
          <p className="symposia-page-description">
            Carga la versión corregida en PDF de tus artículos aceptados para solicitar el aval de
            presentación por parte de los jurados.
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
          Cargando tus artículos aceptados…
        </div>
      ) : !error && rows.length === 0 ? (
        <div
          className="rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600"
          role="status"
        >
          No tienes artículos en estado Aceptado o Con aval para presentación en este momento.
        </div>
      ) : (
        <div className="grid min-w-0 grid-cols-1 gap-4">
          {rows.map((row) => (
            <CorrectedSubmissionCard
              key={row.article.id}
              article={row.article}
              summary={row.summary}
              onUploaded={handleUploaded}
            />
          ))}
        </div>
      )}
    </section>
  );
};
