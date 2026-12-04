import { z } from 'zod';

const isValidCalendarDate = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  const date = new Date(year, month - 1, day);
  return (
    date.getFullYear() === year &&
    date.getMonth() === month - 1 &&
    date.getDate() === day
  );
};

const weekdayOf = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day, 12).getDay();
};

export const scheduleConfigSchema = z
  .object({
    fecha_inicio_evento_lunes: z
      .string()
      .regex(/^\d{4}-\d{2}-\d{2}$/, 'Ingresa una fecha válida.')
      .refine(isValidCalendarDate, 'Ingresa una fecha válida.'),
    fecha_fin_evento_viernes: z
      .string()
      .regex(/^\d{4}-\d{2}-\d{2}$/, 'Ingresa una fecha válida.')
      .refine(isValidCalendarDate, 'Ingresa una fecha válida.'),
    duracion_ponencia_minutos: z
      .number({ error: 'Ingresa una duración válida.' })
      .int('La duración debe ser un número entero.')
      .min(1, 'La duración debe ser mayor que cero.'),
    hora_inicio_jornada: z
      .string()
      .regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Ingresa una hora válida.'),
    hora_fin_jornada: z
      .string()
      .regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Ingresa una hora válida.'),
    hora_inicio_almuerzo: z
      .string()
      .regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Ingresa una hora válida.'),
    hora_fin_almuerzo: z
      .string()
      .regex(/^([01]\d|2[0-3]):[0-5]\d$/, 'Ingresa una hora válida.'),
    salas: z
      .array(
        z.object({
          nombre_sala: z
            .string()
            .trim()
            .min(1, 'Ingresa el nombre de la sala.')
            .max(120, 'El nombre admite hasta 120 caracteres.'),
          capacidad: z
            .number({ error: 'Ingresa una capacidad válida.' })
            .int('La capacidad debe ser un número entero.')
            .min(1, 'La capacidad mínima es 1.'),
        })
      )
      .min(1, 'Agrega al menos una sala.'),
  })
  .superRefine((values, context) => {
    if (
      isValidCalendarDate(values.fecha_inicio_evento_lunes) &&
      weekdayOf(values.fecha_inicio_evento_lunes) !== 1
    ) {
      context.addIssue({
        code: 'custom',
        path: ['fecha_inicio_evento_lunes'],
        message: 'La fecha de inicio debe ser lunes.',
      });
    }

    if (
      isValidCalendarDate(values.fecha_fin_evento_viernes) &&
      weekdayOf(values.fecha_fin_evento_viernes) !== 5
    ) {
      context.addIssue({
        code: 'custom',
        path: ['fecha_fin_evento_viernes'],
        message: 'La fecha de fin debe ser viernes.',
      });
    }

    if (values.fecha_fin_evento_viernes < values.fecha_inicio_evento_lunes) {
      context.addIssue({
        code: 'custom',
        path: ['fecha_fin_evento_viernes'],
        message: 'La fecha de fin debe ser posterior o igual a la fecha de inicio.',
      });
    }

    if (values.hora_fin_jornada <= values.hora_inicio_jornada) {
      context.addIssue({
        code: 'custom',
        path: ['hora_fin_jornada'],
        message: 'La hora de fin debe ser posterior a la hora de inicio.',
      });
    }

    if (values.hora_fin_almuerzo <= values.hora_inicio_almuerzo) {
      context.addIssue({
        code: 'custom',
        path: ['hora_fin_almuerzo'],
        message: 'La hora de fin del almuerzo debe ser posterior a la de inicio.',
      });
    }

    if (
      values.hora_inicio_almuerzo < values.hora_inicio_jornada ||
      values.hora_fin_almuerzo > values.hora_fin_jornada
    ) {
      context.addIssue({
        code: 'custom',
        path: ['hora_inicio_almuerzo'],
        message: 'El almuerzo debe estar dentro del horario de la jornada.',
      });
    }
  });

export type ScheduleConfigValues = z.infer<typeof scheduleConfigSchema>;
