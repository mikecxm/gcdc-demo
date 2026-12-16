import { useEffect, useRef, type ReactNode } from 'react';
import { Building2, Clock3, Download, MapPin, X } from 'lucide-react';
import type { PublicScheduleSession } from '../../types/publicSchedule';

interface PaperPresentationDetailModalProps {
  session: PublicScheduleSession | null;
  onClose: () => void;
  ratingSlot?: ReactNode;
}

const formatDate = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  return new Intl.DateTimeFormat('es-CO', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date(year, month - 1, day, 12));
};

const getSafePdfUrl = (value: string | null) => {
  if (!value) return null;

  try {
    const origin =
      typeof window === 'undefined' ? 'https://public-schedule.invalid' : window.location.origin;
    const url = new URL(value, origin);
    return url.protocol === 'https:' || url.protocol === 'http:' ? value : null;
  } catch {
    return null;
  }
};

export const PaperPresentationDetailModal = ({
  session,
  onClose,
  ratingSlot,
}: PaperPresentationDetailModalProps) => {
  const dialogRef = useRef<HTMLElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!session) return;

    const previouslyFocused = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeButtonRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key !== 'Tab') return;

      const focusableElements = dialogRef.current?.querySelectorAll<HTMLElement>(
        'a[href], button:not(:disabled), [tabindex]:not([tabindex="-1"])'
      );
      if (!focusableElements?.length) {
        event.preventDefault();
        dialogRef.current?.focus();
        return;
      }

      const first = focusableElements[0];
      const last = focusableElements[focusableElements.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = previousOverflow;
      if (previouslyFocused instanceof HTMLElement && previouslyFocused.isConnected) {
        previouslyFocused.focus();
      }
    };
  }, [onClose, session]);

  if (!session) return null;

  const pdfUrl = session.paper.pdf.available
    ? getSafePdfUrl(session.paper.pdf.download_url)
    : null;

  return (
    <div
      className="fixed inset-0 z-[100] flex items-start justify-center overflow-y-auto bg-slate-950/60 p-2 backdrop-blur-sm sm:items-center sm:p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="paper-presentation-title"
        tabIndex={-1}
        className="my-auto flex max-h-[calc(100dvh-1rem)] w-full min-w-0 max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl sm:max-h-[calc(100dvh-2rem)]"
      >
        <header className="flex min-w-0 items-start justify-between gap-4 border-b border-slate-200 bg-slate-50 p-4 sm:p-6">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
              {session.paper.thematic_line}
            </p>
            <h2
              id="paper-presentation-title"
              className="mt-2 break-words text-lg font-bold leading-snug text-slate-900 sm:text-2xl"
            >
              {session.paper.title}
            </h2>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Cerrar detalle de ponencia"
            className="shrink-0 rounded-xl p-2 text-slate-500 transition hover:bg-slate-200 hover:text-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>

        <div className="min-w-0 space-y-6 overflow-y-auto p-4 sm:p-6">
          <dl className="grid min-w-0 gap-3 rounded-xl bg-slate-50 p-4 text-sm sm:grid-cols-2">
            <div className="flex min-w-0 items-start gap-2">
              <Clock3 className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" aria-hidden="true" />
              <div className="min-w-0">
                <dt className="font-medium text-slate-500">Fecha y horario</dt>
                <dd className="mt-1 break-words text-slate-900">
                  {formatDate(session.date)} · {session.start_time.slice(0, 5)}–
                  {session.end_time.slice(0, 5)}
                </dd>
              </div>
            </div>
            <div className="flex min-w-0 items-start gap-2">
              <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" aria-hidden="true" />
              <div className="min-w-0">
                <dt className="font-medium text-slate-500">Sala</dt>
                <dd className="break-words text-slate-900">{session.room.name}</dd>
              </div>
            </div>
          </dl>

          <section aria-labelledby="paper-authors-title" className="min-w-0 space-y-3">
            <h3 id="paper-authors-title" className="text-sm font-semibold text-slate-900">
              Autores
            </h3>
            <ul className="grid min-w-0 gap-3 sm:grid-cols-2">
              {session.paper.authors.map((author, index) => (
                <li
                  key={`${author.role}-${author.name}-${index}`}
                  className="min-w-0 rounded-xl border border-slate-200 p-3"
                >
                  <p className="break-words text-sm font-medium text-slate-900">
                    {author.name}
                    {author.role === 'responsible' && (
                      <span className="ml-1 text-xs font-normal text-slate-500">
                        (autor responsable)
                      </span>
                    )}
                  </p>
                  <p className="mt-1 flex min-w-0 items-start gap-1.5 break-words text-xs text-slate-600">
                    <Building2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
                    {author.affiliation}
                  </p>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="paper-abstract-title" className="min-w-0 space-y-2">
            <h3 id="paper-abstract-title" className="text-sm font-semibold text-slate-900">
              Resumen
            </h3>
            <p className="break-words rounded-xl border border-slate-200 p-4 text-sm leading-relaxed text-slate-700 [overflow-wrap:anywhere]">
              {session.paper.abstract}
            </p>
          </section>

          <section aria-labelledby="paper-keywords-title" className="min-w-0 space-y-2">
            <h3 id="paper-keywords-title" className="text-sm font-semibold text-slate-900">
              Palabras clave
            </h3>
            {session.paper.keywords.length > 0 ? (
              <ul className="flex min-w-0 flex-wrap gap-2">
                {session.paper.keywords.map((keyword, index) => (
                  <li
                    key={`${keyword}-${index}`}
                    className="max-w-full break-words rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-800"
                  >
                    {keyword}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500">No hay palabras clave disponibles.</p>
            )}
          </section>

          {ratingSlot}
        </div>

        {pdfUrl && (
          <footer className="border-t border-slate-200 bg-slate-50 p-4 sm:px-6">
            <a
              href={pdfUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-700 px-4 py-3 text-sm font-semibold text-white transition hover:bg-indigo-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 focus-visible:ring-offset-2 sm:w-auto"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Ver PDF de la ponencia
            </a>
          </footer>
        )}
      </section>
    </div>
  );
};
