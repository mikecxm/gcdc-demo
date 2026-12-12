import type {
  ScheduleGenerateConfiguration,
  ScheduleSession,
} from '../../types/schedule';

export interface ScheduleDropTarget {
  day: string;
  roomId: number;
  startTime: string;
}

const toMinutes = (value: string): number => {
  const [hours, minutes] = value.slice(0, 5).split(':').map(Number);
  return hours * 60 + minutes;
};

const fromMinutes = (value: number): string =>
  `${String(Math.floor(value / 60)).padStart(2, '0')}:${String(value % 60).padStart(2, '0')}:00`;

export const getSessionDurationMinutes = (session: ScheduleSession): number =>
  Math.max(1, toMinutes(session.hora_fin) - toMinutes(session.hora_inicio));

export const moveScheduleSession = (
  session: ScheduleSession,
  target: ScheduleDropTarget
): ScheduleSession => {
  const start = toMinutes(target.startTime);
  return {
    ...session,
    dia_semana: target.day,
    sala_id: target.roomId,
    hora_inicio: fromMinutes(start),
    hora_fin: fromMinutes(start + getSessionDurationMinutes(session)),
    agenda_publicada: false,
  };
};

export const getScheduleMoveConflict = (
  movingSession: ScheduleSession,
  target: ScheduleDropTarget,
  sessions: ScheduleSession[]
): string | null => {
  const start = toMinutes(target.startTime);
  const end = start + getSessionDurationMinutes(movingSession);

  for (const other of sessions) {
    if (other.id === movingSession.id || other.dia_semana !== target.day) continue;

    const overlaps =
      start < toMinutes(other.hora_fin) &&
      toMinutes(other.hora_inicio) < end;
    if (!overlaps) continue;

    if (other.sala_id === target.roomId) {
      return `La sala ${other.nombre_sala} ya tiene una ponencia en ese horario.`;
    }

    if (other.autor_responsable === movingSession.autor_responsable) {
      return `${movingSession.autor_responsable} ya tiene otra ponencia en ese horario.`;
    }
  }

  return null;
};

export const getWeekdayDates = (
  configuration: ScheduleGenerateConfiguration
): string[] => {
  const dates: string[] = [];
  const cursor = new Date(`${configuration.fecha_inicio_evento_lunes}T12:00:00`);
  const last = new Date(`${configuration.fecha_fin_evento_viernes}T12:00:00`);

  while (cursor <= last) {
    if (cursor.getDay() >= 1 && cursor.getDay() <= 5) {
      dates.push(
        [
          cursor.getFullYear(),
          String(cursor.getMonth() + 1).padStart(2, '0'),
          String(cursor.getDate()).padStart(2, '0'),
        ].join('-')
      );
    }
    cursor.setDate(cursor.getDate() + 1);
  }

  return dates;
};

export const getScheduleTimeSlots = (
  configuration: ScheduleGenerateConfiguration
): string[] => {
  const toMinutesOfDay = (value: string) => toMinutes(value);
  const start = toMinutesOfDay(configuration.hora_inicio_jornada);
  const end = toMinutesOfDay(configuration.hora_fin_jornada);
  const lunchStart = toMinutesOfDay(configuration.hora_inicio_almuerzo);
  const lunchEnd = toMinutesOfDay(configuration.hora_fin_almuerzo);
  const duration = configuration.duracion_ponencia_minutos;
  const slots: string[] = [];

  for (let cursor = start; cursor + duration <= end; cursor += duration) {
    if (cursor < lunchEnd && cursor + duration > lunchStart) continue;
    slots.push(fromMinutes(cursor));
  }

  return slots;
};

export const formatScheduleDate = (value: string): string => {
  const [year, month, day] = value.split('-').map(Number);
  return new Intl.DateTimeFormat('es-CO', {
    weekday: 'long',
    day: 'numeric',
    month: 'short',
  }).format(new Date(year, month - 1, day, 12));
};
