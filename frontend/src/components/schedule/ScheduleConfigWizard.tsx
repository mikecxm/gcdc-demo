import { useEffect, useRef, useState, type FormEvent } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useFieldArray, useForm } from 'react-hook-form';
import { AlertCircle, Loader2, Plus, Trash2 } from 'lucide-react';
import { useAuth } from '../../context/SessionContext';
import {
  buildScheduleGenerateRequest,
  generateSchedule,
  getScheduleApiErrorMessage,
} from '../../services/scheduleApi';
import type { ScheduleGenerateConfiguration } from '../../types/schedule';
import { scheduleConfigSchema, type ScheduleConfigValues } from './scheduleConfigSchema';
import { createDemoWorkspace } from './scheduleDemo';
import {
  flattenScheduleSessions,
  getScheduleStorageErrorMessage,
  readScheduleWorkspace,
  saveScheduleWorkspace,
  type ScheduleWorkspaceSnapshot,
} from './scheduleWorkspaceStorage';
import { SchedulePreview } from './SchedulePreview';

const fieldClassName =
  'mt-1 block w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 shadow-sm outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20';

export const ScheduleConfigWizard = () => {
  const { session } = useAuth();
  const role = session?.activeRole;
  const canGenerate = role === 'COMITE';
  const [initialWorkspaceState] = useState(() => {
    try {
      return { workspace: readScheduleWorkspace(), error: null };
    } catch (error: unknown) {
      return {
        workspace: null,
        error: getScheduleStorageErrorMessage(error),
      };
    }
  });
  const [workspace, setWorkspace] = useState<ScheduleWorkspaceSnapshot | null>(
    initialWorkspaceState.workspace
  );
  const [storageError, setStorageError] = useState<string | null>(
    initialWorkspaceState.error
  );
  const [requestError, setRequestError] = useState<string | null>(null);
  const [pendingConfiguration, setPendingConfiguration] =
    useState<ScheduleGenerateConfiguration | null>(null);
  const [isConfirmingRegeneration, setIsConfirmingRegeneration] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const generationInProgress = useRef(false);
  const confirmationHeadingRef = useRef<HTMLHeadingElement>(null);
  const schedule = workspace?.schedule ?? null;

  const persistWorkspace = (nextWorkspace: ScheduleWorkspaceSnapshot) => {
    setWorkspace(nextWorkspace);
    try {
      saveScheduleWorkspace(nextWorkspace);
      setStorageError(null);
    } catch (error: unknown) {
      setStorageError(getScheduleStorageErrorMessage(error));
    }
  };

  const {
    register,
    control,
    reset,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ScheduleConfigValues>({
    resolver: zodResolver(scheduleConfigSchema),
    mode: 'onBlur',
    defaultValues: workspace
      ? { ...workspace.configuration }
      : {
          fecha_inicio_evento_lunes: '',
          fecha_fin_evento_viernes: '',
          duracion_ponencia_minutos: 45,
          hora_inicio_jornada: '08:00',
          hora_fin_jornada: '18:00',
          hora_inicio_almuerzo: '',
          hora_fin_almuerzo: '',
          salas: [{ nombre_sala: '', capacidad: 1 }],
        },
  });

  const { fields, append, remove } = useFieldArray({ control, name: 'salas' });

  useEffect(() => {
    if (!isConfirmingRegeneration) return;
    confirmationHeadingRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !generationInProgress.current) {
        setIsConfirmingRegeneration(false);
        setPendingConfiguration(null);
      }
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [isConfirmingRegeneration]);

  const runGeneration = async (
    configuration: ScheduleGenerateConfiguration,
    configId?: number
  ) => {
    if (generationInProgress.current) return;
    generationInProgress.current = true;
    setIsGenerating(true);
    setRequestError(null);
    try {
      const request = buildScheduleGenerateRequest(configuration, configId);
      const generatedSchedule = await generateSchedule(request);
      const generatedSessions = flattenScheduleSessions(generatedSchedule);
      persistWorkspace({
        source: 'generated',
        schedule: generatedSchedule,
        configuration,
        sessions: generatedSessions,
        published: generatedSessions.some((item) => item.agenda_publicada),
      });
      setIsConfirmingRegeneration(false);
      setPendingConfiguration(null);
    } catch (error: unknown) {
      setRequestError(getScheduleApiErrorMessage(error));
    } finally {
      generationInProgress.current = false;
      setIsGenerating(false);
    }
  };

  const onValidSubmit = async (configuration: ScheduleConfigValues) => {
    if (workspace?.source === 'generated') {
      setPendingConfiguration(configuration);
      setIsConfirmingRegeneration(true);
      return;
    }
    await runGeneration(configuration);
  };

  const confirmRegeneration = async () => {
    if (!pendingConfiguration || workspace?.source !== 'generated') return;
    await runGeneration(pendingConfiguration, workspace.schedule.config_id);
  };

  const submitForm = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void handleSubmit(onValidSubmit)(event);
  };

  const isBusy = isSubmitting || isGenerating;
  const hasScheduleSessions = Boolean(workspace?.sessions.length);

  const loadDemo = () => {
    const demoWorkspace = createDemoWorkspace();
    persistWorkspace(demoWorkspace);
    reset(demoWorkspace.configuration);
    setRequestError(null);
  };

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
          CONFERENCIA SYMPOSIA 2026 · AGENDA
        </p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">
          {role === 'AUTOR' ? 'Agenda del Evento' : 'Configuración de agenda'}
        </h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Configura las fechas, jornadas y salas o explora el tablero de demostración.
        </p>
      </header>

      {storageError && (
        <p
          data-testid="hu17-storage-error-alert"
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {storageError}
        </p>
      )}

      {!hasScheduleSessions && (
        <div
          data-testid="hu17-demo-empty-state"
          className="flex flex-col items-start justify-between gap-3 rounded-2xl border border-violet-200 bg-violet-50 p-4 sm:flex-row sm:items-center"
        >
          <div>
            <h2 className="font-semibold text-violet-950">¿Quieres probar el tablero?</h2>
            <p className="mt-1 text-sm text-violet-800">
              Carga una agenda demo de lunes a viernes con tres salas y escenarios de colisión.
            </p>
          </div>
          <button
            type="button"
            onClick={loadDemo}
            data-testid="hu17-load-demo-btn"
            className="shrink-0 rounded-xl bg-violet-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-violet-800"
          >
            Cargar agenda demo
          </button>
        </div>
      )}

      {!canGenerate && (
        <p
          data-testid="hu17-generation-permission-alert"
          role="status"
          className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
        >
          {role === 'ADMIN'
            ? 'La API actual solo permite generar agendas al rol COMITE. Si ya hay una agenda abierta en esta sesión, puedes revisar y editar su vista previa.'
            : 'Puedes consultar en modo de solo lectura una agenda generada en esta sesión. El backend todavía no ofrece un endpoint para cargar una agenda al abrir la página.'}
        </p>
      )}

      <form
        noValidate
        onSubmit={submitForm}
        aria-busy={isBusy}
        className="space-y-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
      >
        <fieldset
          disabled={!canGenerate || isBusy}
          className="min-w-0 space-y-6 disabled:opacity-70"
        >
        <section aria-labelledby="schedule-dates-title" className="space-y-4">
          <div>
            <h2 id="schedule-dates-title" className="text-base font-semibold text-slate-900">
              Fechas del evento
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              El rango debe comenzar un lunes y terminar un viernes.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="schedule-start-date" className="text-sm font-medium text-slate-700">
                Lunes de inicio
              </label>
              <input
                id="schedule-start-date"
                type="date"
                {...register('fecha_inicio_evento_lunes')}
                aria-invalid={Boolean(errors.fecha_inicio_evento_lunes)}
                aria-describedby={errors.fecha_inicio_evento_lunes ? 'schedule-start-date-error' : undefined}
                className={fieldClassName}
              />
              {errors.fecha_inicio_evento_lunes && (
                <p id="schedule-start-date-error" role="alert" className="mt-1 text-xs text-rose-600">
                  {errors.fecha_inicio_evento_lunes.message}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="schedule-end-date" className="text-sm font-medium text-slate-700">
                Viernes de finalización
              </label>
              <input
                id="schedule-end-date"
                type="date"
                {...register('fecha_fin_evento_viernes')}
                aria-invalid={Boolean(errors.fecha_fin_evento_viernes)}
                aria-describedby={errors.fecha_fin_evento_viernes ? 'schedule-end-date-error' : undefined}
                className={fieldClassName}
              />
              {errors.fecha_fin_evento_viernes && (
                <p id="schedule-end-date-error" role="alert" className="mt-1 text-xs text-rose-600">
                  {errors.fecha_fin_evento_viernes.message}
                </p>
              )}
            </div>
          </div>
        </section>

        <section aria-labelledby="schedule-hours-title" className="space-y-4">
          <div>
            <h2 id="schedule-hours-title" className="text-base font-semibold text-slate-900">
              Horarios y ponencias
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              El almuerzo debe quedar dentro de la jornada.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label htmlFor="schedule-duration" className="text-sm font-medium text-slate-700">
                Duración de ponencia (minutos)
              </label>
              <input
                id="schedule-duration"
                type="number"
                min={1}
                step={1}
                {...register('duracion_ponencia_minutos', { valueAsNumber: true })}
                aria-invalid={Boolean(errors.duracion_ponencia_minutos)}
                className={fieldClassName}
              />
              {errors.duracion_ponencia_minutos && (
                <p role="alert" className="mt-1 text-xs text-rose-600">
                  {errors.duracion_ponencia_minutos.message}
                </p>
              )}
            </div>
            {([
              ['hora_inicio_jornada', 'Inicio de jornada'],
              ['hora_fin_jornada', 'Fin de jornada'],
              ['hora_inicio_almuerzo', 'Inicio del almuerzo'],
              ['hora_fin_almuerzo', 'Fin del almuerzo'],
            ] as const).map(([fieldName, label]) => {
              const error = errors[fieldName];
              return (
                <div key={fieldName}>
                  <label htmlFor={`schedule-${fieldName}`} className="text-sm font-medium text-slate-700">
                    {label}
                  </label>
                  <input
                    id={`schedule-${fieldName}`}
                    type="time"
                    step={60}
                    {...register(fieldName)}
                    aria-invalid={Boolean(error)}
                    className={fieldClassName}
                  />
                  {error && (
                    <p role="alert" className="mt-1 text-xs text-rose-600">
                      {error.message}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        <section aria-labelledby="schedule-rooms-title" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 id="schedule-rooms-title" className="text-base font-semibold text-slate-900">
                Salas
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Agrega al menos una sala con capacidad mayor que cero.
              </p>
            </div>
            <button
              type="button"
              onClick={() => append({ nombre_sala: '', capacidad: 1 })}
              disabled={isBusy}
              className="inline-flex items-center gap-2 rounded-xl border border-indigo-200 px-3 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Agregar sala
            </button>
          </div>

          {fields.map((field, index) => (
            <fieldset key={field.id} className="grid gap-3 rounded-xl border border-slate-200 p-3 sm:grid-cols-[1fr_12rem_auto] sm:items-end">
              <legend className="px-1 text-xs font-semibold text-slate-600">
                Sala {index + 1}
              </legend>
              <div>
                <label htmlFor={`schedule-room-name-${field.id}`} className="text-sm font-medium text-slate-700">
                  Nombre de sala
                </label>
                <input
                  id={`schedule-room-name-${field.id}`}
                  maxLength={120}
                  {...register(`salas.${index}.nombre_sala`)}
                  aria-invalid={Boolean(errors.salas?.[index]?.nombre_sala)}
                  className={fieldClassName}
                />
                {errors.salas?.[index]?.nombre_sala && (
                  <p role="alert" className="mt-1 text-xs text-rose-600">
                    {errors.salas[index]?.nombre_sala?.message}
                  </p>
                )}
              </div>
              <div>
                <label htmlFor={`schedule-room-capacity-${field.id}`} className="text-sm font-medium text-slate-700">
                  Capacidad
                </label>
                <input
                  id={`schedule-room-capacity-${field.id}`}
                  type="number"
                  min={1}
                  step={1}
                  {...register(`salas.${index}.capacidad`, { valueAsNumber: true })}
                  aria-invalid={Boolean(errors.salas?.[index]?.capacidad)}
                  className={fieldClassName}
                />
                {errors.salas?.[index]?.capacidad && (
                  <p role="alert" className="mt-1 text-xs text-rose-600">
                    {errors.salas[index]?.capacidad?.message}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => remove(index)}
                disabled={isBusy}
                aria-label={`Eliminar sala ${index + 1}`}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl px-3 text-sm font-medium text-rose-700 hover:bg-rose-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 disabled:opacity-50"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                <span className="sm:sr-only">Eliminar</span>
              </button>
            </fieldset>
          ))}
          {errors.salas?.root?.message && (
            <p role="alert" className="text-xs text-rose-600">
              {errors.salas.root.message}
            </p>
          )}
        </section>

        {requestError && (
          <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{requestError}</span>
          </div>
        )}

        <div className="flex flex-col gap-3 border-t border-slate-200 pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-slate-500">
            La generación se ejecuta y guarda directamente en el servidor.
          </p>
          <button
            type="submit"
            disabled={isBusy || !canGenerate}
            className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isBusy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
            {isBusy ? 'Generando agenda…' : schedule ? 'Generar agenda nuevamente' : 'Generar agenda'}
          </button>
        </div>
        </fieldset>
      </form>

      {isConfirmingRegeneration && (
        <section
          role="region"
          aria-live="assertive"
          aria-labelledby="schedule-regeneration-title"
          aria-describedby="schedule-regeneration-description"
          className="rounded-2xl border border-amber-300 bg-amber-50 p-4 sm:p-5"
        >
          <h2
            id="schedule-regeneration-title"
            ref={confirmationHeadingRef}
            tabIndex={-1}
            className="font-semibold text-amber-950 focus:outline-none"
          >
            Confirmar una nueva generación
          </h2>
          <p id="schedule-regeneration-description" className="mt-1 text-sm text-amber-900">
            Ya se recibió una agenda generada en esta sesión. El servidor volverá a ejecutar y guardar la configuración.
          </p>
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setIsConfirmingRegeneration(false);
                setPendingConfiguration(null);
              }}
              disabled={isGenerating}
              className="rounded-xl border border-amber-300 bg-white px-4 py-2 text-sm font-medium text-amber-950 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-600 disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={() => void confirmRegeneration()}
              disabled={isGenerating || !pendingConfiguration}
              className="inline-flex items-center gap-2 rounded-xl bg-amber-800 px-4 py-2 text-sm font-semibold text-white hover:bg-amber-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-700 focus-visible:ring-offset-2 disabled:opacity-50"
            >
              {isGenerating && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              Confirmar generación
            </button>
          </div>
        </section>
      )}

      {isGenerating && (
        <p role="status" aria-live="polite" className="text-sm text-indigo-700">
          Procesando la generación de agenda…
        </p>
      )}

      {schedule && workspace && (
        <SchedulePreview
          schedule={schedule}
          isDemo={workspace.source === 'demo'}
          workspace={workspace}
          onWorkspaceChange={persistWorkspace}
          onResetDemo={loadDemo}
        />
      )}
    </div>
  );
};
