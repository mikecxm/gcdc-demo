import type {
  ScheduleGenerateConfiguration,
  ScheduleGenerateResponse,
  ScheduleSession,
} from '../../types/schedule';

export type ScheduleSource = 'demo' | 'generated';

export interface ScheduleWorkspaceSnapshot {
  source: ScheduleSource;
  schedule: ScheduleGenerateResponse;
  configuration: ScheduleGenerateConfiguration;
  sessions: ScheduleSession[];
  published: boolean;
}

export const flattenScheduleSessions = (
  schedule: ScheduleGenerateResponse
): ScheduleSession[] =>
  schedule.schedule_matrix.flatMap((day) =>
    day.salas.flatMap((room) => room.sesiones)
  );

const STORAGE_KEY = 'symposia_hu17_schedule_workspace_v1';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null;

const isScheduleSession = (value: unknown): value is ScheduleSession =>
  isRecord(value) &&
  typeof value.id === 'number' &&
  typeof value.articulo_id === 'number' &&
  typeof value.titulo_articulo === 'string' &&
  typeof value.linea_tematica === 'string' &&
  typeof value.autor_responsable === 'string' &&
  typeof value.sala_id === 'number' &&
  typeof value.nombre_sala === 'string' &&
  typeof value.dia_semana === 'string' &&
  typeof value.hora_inicio === 'string' &&
  typeof value.hora_fin === 'string' &&
  typeof value.agenda_publicada === 'boolean';

const isConfiguration = (
  value: unknown
): value is ScheduleGenerateConfiguration =>
  isRecord(value) &&
  typeof value.fecha_inicio_evento_lunes === 'string' &&
  typeof value.fecha_fin_evento_viernes === 'string' &&
  typeof value.duracion_ponencia_minutos === 'number' &&
  typeof value.hora_inicio_jornada === 'string' &&
  typeof value.hora_fin_jornada === 'string' &&
  typeof value.hora_inicio_almuerzo === 'string' &&
  typeof value.hora_fin_almuerzo === 'string' &&
  Array.isArray(value.salas) &&
  value.salas.every(
    (room) =>
      isRecord(room) &&
      typeof room.nombre_sala === 'string' &&
      typeof room.capacidad === 'number'
  );

const isSchedule = (value: unknown): value is ScheduleGenerateResponse =>
  isRecord(value) &&
  typeof value.config_id === 'number' &&
  typeof value.execution_time_seconds === 'number' &&
  typeof value.total_eligible_articles === 'number' &&
  typeof value.scheduled_count === 'number' &&
  typeof value.unscheduled_count === 'number' &&
  Array.isArray(value.unscheduled_articles) &&
  value.unscheduled_articles.every(
    (article) =>
      isRecord(article) &&
      typeof article.article_id === 'number' &&
      typeof article.title === 'string' &&
      typeof article.thematic_line === 'string' &&
      typeof article.reason === 'string'
  ) &&
  Array.isArray(value.thematic_line_summary) &&
  value.thematic_line_summary.every(
    (line) =>
      isRecord(line) &&
      typeof line.thematic_line === 'string' &&
      typeof line.scheduled_count === 'number'
  ) &&
  Array.isArray(value.schedule_matrix) &&
  value.schedule_matrix.every(
    (day) =>
      isRecord(day) &&
      typeof day.dia_semana === 'string' &&
      Array.isArray(day.salas) &&
      day.salas.every(
        (room) =>
          isRecord(room) &&
          typeof room.nombre_sala === 'string' &&
          Array.isArray(room.sesiones) &&
          room.sesiones.every(isScheduleSession)
      )
  );

const isWorkspaceSnapshot = (
  value: unknown
): value is ScheduleWorkspaceSnapshot =>
  isRecord(value) &&
  (value.source === 'demo' || value.source === 'generated') &&
  isSchedule(value.schedule) &&
  isConfiguration(value.configuration) &&
  Array.isArray(value.sessions) &&
  value.sessions.every(isScheduleSession) &&
  typeof value.published === 'boolean';

export const readScheduleWorkspace = (): ScheduleWorkspaceSnapshot | null => {
  if (typeof window === 'undefined') return null;

  const serialized = window.sessionStorage.getItem(STORAGE_KEY);
  if (serialized === null) return null;

  let parsed: unknown;
  try {
    parsed = JSON.parse(serialized);
  } catch (error: unknown) {
    if (error instanceof SyntaxError) {
      throw new Error('El estado local de la agenda está dañado; puedes cargar una nueva agenda demo.');
    }
    throw error;
  }

  if (!isWorkspaceSnapshot(parsed)) {
    throw new Error('El estado local de la agenda no tiene un formato válido; puedes cargar una nueva agenda demo.');
  }

  return parsed;
};

export const saveScheduleWorkspace = (
  workspace: ScheduleWorkspaceSnapshot
): void => {
  if (typeof window === 'undefined') {
    throw new Error('El almacenamiento de sesión no está disponible en este entorno.');
  }
  window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(workspace));
};

export const getScheduleStorageErrorMessage = (error: unknown): string =>
  error instanceof Error
    ? error.message
    : 'No fue posible guardar la agenda en el almacenamiento de esta sesión.';
