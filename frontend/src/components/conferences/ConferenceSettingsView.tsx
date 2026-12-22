import { useEffect, useState, type FormEvent } from 'react';
import { AlertCircle, CheckCircle2, Loader2, Save } from 'lucide-react';
import {
  getConferenceApiErrorMessage,
  getConferenceConfiguration,
  saveConferenceConfiguration,
  type ConferenceConfiguration,
  type ConferenceConfigurationInput,
} from '../../services/conferenceApi';

type ConferenceFormValues = Omit<
  ConferenceConfigurationInput,
  'talk_duration_minutes'
> & {
  talk_duration_minutes: string;
};

const EMPTY_FORM: ConferenceFormValues = {
  edition_name: '',
  submission_deadline: '',
  evaluation_deadline: '',
  presentation_version_deadline: '',
  publication_version_deadline: '',
  event_start_date: '',
  event_end_date: '',
  talk_duration_minutes: '45',
};

const fieldClassName =
  'mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 shadow-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20';

const toFormValues = (
  configuration: ConferenceConfiguration
): ConferenceFormValues => ({
  edition_name: configuration.edition_name,
  submission_deadline: configuration.submission_deadline,
  evaluation_deadline: configuration.evaluation_deadline,
  presentation_version_deadline: configuration.presentation_version_deadline,
  publication_version_deadline: configuration.publication_version_deadline,
  event_start_date: configuration.event_start_date,
  event_end_date: configuration.event_end_date,
  talk_duration_minutes: String(configuration.talk_duration_minutes),
});

export const ConferenceSettingsView = () => {
  const [values, setValues] = useState<ConferenceFormValues>(EMPTY_FORM);
  const [hasConfiguration, setHasConfiguration] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getConferenceConfiguration(controller.signal)
      .then((configuration) => {
        if (controller.signal.aborted) return;
        if (configuration) {
          setValues(toFormValues(configuration));
          setHasConfiguration(true);
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setErrorMessage(getConferenceApiErrorMessage(error));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });

    return () => controller.abort();
  }, []);

  const updateField = (field: keyof ConferenceFormValues, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSaving) return;

    if (!values.edition_name.trim()) {
      setErrorMessage('Ingresa el nombre de la edición.');
      return;
    }
    if (values.event_end_date < values.event_start_date) {
      setErrorMessage('La fecha de fin del evento debe ser igual o posterior a la de inicio.');
      return;
    }

    const talkDuration = Number(values.talk_duration_minutes);
    if (!Number.isSafeInteger(talkDuration) || talkDuration < 1) {
      setErrorMessage('La duración de cada ponencia debe ser un número entero positivo.');
      return;
    }

    const payload: ConferenceConfigurationInput = {
      ...values,
      edition_name: values.edition_name.trim(),
      talk_duration_minutes: talkDuration,
    };

    setIsSaving(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const saved = await saveConferenceConfiguration(payload);
      setValues(toFormValues(saved));
      setHasConfiguration(true);
      setSuccessMessage('La configuración de la conferencia se guardó correctamente.');
    } catch (error: unknown) {
      setErrorMessage(getConferenceApiErrorMessage(error));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
          Administración
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">
          Configuración de conferencia
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Define la edición y sus fechas. La fecha límite de postulación debe estar vigente
          para que los autores puedan enviar artículos.
        </p>
      </header>

      {isLoading ? (
        <div
          className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-sm"
          role="status"
        >
          <Loader2 className="h-5 w-5 animate-spin text-indigo-600" aria-hidden="true" />
          Cargando configuración…
        </div>
      ) : (
        <form
          onSubmit={handleSubmit}
          aria-busy={isSaving}
          className="space-y-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
        >
          {!hasConfiguration && (
            <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              Aún no hay una conferencia configurada. Completa los datos para crearla.
            </p>
          )}

          {errorMessage && (
            <p
              className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
              role="alert"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              {errorMessage}
            </p>
          )}

          {successMessage && (
            <p
              className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
              role="status"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              {successMessage}
            </p>
          )}

          <section aria-labelledby="conference-edition-title" className="space-y-4">
            <div>
              <h2
                id="conference-edition-title"
                className="text-base font-semibold text-slate-900"
              >
                Edición
              </h2>
            </div>
            <div>
              <label
                htmlFor="conference-edition-name"
                className="text-sm font-medium text-slate-700"
              >
                Nombre de la edición
              </label>
              <input
                id="conference-edition-name"
                type="text"
                required
                maxLength={100}
                value={values.edition_name}
                onChange={(event) => updateField('edition_name', event.target.value)}
                className={fieldClassName}
                placeholder="Ej. Symposia 2027"
              />
            </div>
          </section>

          <section aria-labelledby="conference-deadlines-title" className="space-y-4">
            <div>
              <h2
                id="conference-deadlines-title"
                className="text-base font-semibold text-slate-900"
              >
                Fechas límite
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Usa las fechas oficiales aprobadas por el comité.
              </p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="conference-submission-deadline"
                  className="text-sm font-medium text-slate-700"
                >
                  Postulación de artículos
                </label>
                <input
                  id="conference-submission-deadline"
                  type="date"
                  required
                  value={values.submission_deadline}
                  onChange={(event) => updateField('submission_deadline', event.target.value)}
                  className={fieldClassName}
                />
              </div>
              <div>
                <label
                  htmlFor="conference-evaluation-deadline"
                  className="text-sm font-medium text-slate-700"
                >
                  Evaluación
                </label>
                <input
                  id="conference-evaluation-deadline"
                  type="date"
                  required
                  value={values.evaluation_deadline}
                  onChange={(event) => updateField('evaluation_deadline', event.target.value)}
                  className={fieldClassName}
                />
              </div>
              <div>
                <label
                  htmlFor="conference-presentation-deadline"
                  className="text-sm font-medium text-slate-700"
                >
                  Versión para presentación
                </label>
                <input
                  id="conference-presentation-deadline"
                  type="date"
                  required
                  value={values.presentation_version_deadline}
                  onChange={(event) =>
                    updateField('presentation_version_deadline', event.target.value)
                  }
                  className={fieldClassName}
                />
              </div>
              <div>
                <label
                  htmlFor="conference-publication-deadline"
                  className="text-sm font-medium text-slate-700"
                >
                  Versión para publicación
                </label>
                <input
                  id="conference-publication-deadline"
                  type="date"
                  required
                  value={values.publication_version_deadline}
                  onChange={(event) =>
                    updateField('publication_version_deadline', event.target.value)
                  }
                  className={fieldClassName}
                />
              </div>
            </div>
          </section>

          <section aria-labelledby="conference-event-title" className="space-y-4">
            <div>
              <h2
                id="conference-event-title"
                className="text-base font-semibold text-slate-900"
              >
                Evento
              </h2>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="conference-event-start"
                  className="text-sm font-medium text-slate-700"
                >
                  Fecha de inicio
                </label>
                <input
                  id="conference-event-start"
                  type="date"
                  required
                  value={values.event_start_date}
                  onChange={(event) => updateField('event_start_date', event.target.value)}
                  className={fieldClassName}
                />
              </div>
              <div>
                <label
                  htmlFor="conference-event-end"
                  className="text-sm font-medium text-slate-700"
                >
                  Fecha de fin
                </label>
                <input
                  id="conference-event-end"
                  type="date"
                  required
                  min={values.event_start_date || undefined}
                  value={values.event_end_date}
                  onChange={(event) => updateField('event_end_date', event.target.value)}
                  className={fieldClassName}
                />
              </div>
              <div>
                <label
                  htmlFor="conference-talk-duration"
                  className="text-sm font-medium text-slate-700"
                >
                  Duración de cada ponencia (minutos)
                </label>
                <input
                  id="conference-talk-duration"
                  type="number"
                  required
                  min={1}
                  step={1}
                  value={values.talk_duration_minutes}
                  onChange={(event) =>
                    updateField('talk_duration_minutes', event.target.value)
                  }
                  className={fieldClassName}
                />
              </div>
            </div>
          </section>

          <div className="flex justify-end border-t border-slate-200 pt-4">
            <button
              type="submit"
              disabled={isSaving}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSaving ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Save className="h-4 w-4" aria-hidden="true" />
              )}
              {isSaving
                ? 'Guardando…'
                : hasConfiguration
                  ? 'Guardar cambios'
                  : 'Crear conferencia'}
            </button>
          </div>
        </form>
      )}
    </div>
  );
};
