import axios from 'axios';
import { apiClient } from './api';

export interface ConferenceConfiguration {
  id: number;
  edition_name: string;
  submission_deadline: string;
  evaluation_deadline: string;
  presentation_version_deadline: string;
  publication_version_deadline: string;
  event_start_date: string;
  event_end_date: string;
  talk_duration_minutes: number;
}

export type ConferenceConfigurationInput = Omit<
  ConferenceConfiguration,
  'id'
>;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const getConfigurationPayload = (value: unknown): unknown => {
  if (
    !isRecord(value) ||
    !Object.prototype.hasOwnProperty.call(value, 'configuration')
  ) {
    throw new Error('El servidor devolvió una respuesta de conferencia no válida.');
  }
  return value.configuration;
};

const isDateOnly = (value: unknown): value is string => {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }
  const parsed = new Date(`${value}T00:00:00.000Z`);
  return (
    !Number.isNaN(parsed.getTime()) &&
    parsed.toISOString().slice(0, 10) === value
  );
};

const parseConferenceConfiguration = (
  value: unknown
): ConferenceConfiguration | null => {
  if (value === null) return null;

  if (
    !isRecord(value) ||
    !Number.isSafeInteger(value.id) ||
    typeof value.edition_name !== 'string' ||
    !isDateOnly(value.submission_deadline) ||
    !isDateOnly(value.evaluation_deadline) ||
    !isDateOnly(value.presentation_version_deadline) ||
    !isDateOnly(value.publication_version_deadline) ||
    !isDateOnly(value.event_start_date) ||
    !isDateOnly(value.event_end_date) ||
    !Number.isSafeInteger(value.talk_duration_minutes) ||
    Number(value.talk_duration_minutes) < 1
  ) {
    throw new Error('El servidor devolvió una configuración de conferencia no válida.');
  }

  return {
    id: Number(value.id),
    edition_name: value.edition_name,
    submission_deadline: value.submission_deadline,
    evaluation_deadline: value.evaluation_deadline,
    presentation_version_deadline: value.presentation_version_deadline,
    publication_version_deadline: value.publication_version_deadline,
    event_start_date: value.event_start_date,
    event_end_date: value.event_end_date,
    talk_duration_minutes: Number(value.talk_duration_minutes),
  };
};

export const getConferenceConfiguration = async (
  signal?: AbortSignal
): Promise<ConferenceConfiguration | null> => {
  const { data } = await apiClient.get<unknown>(
    '/conferences/configuration/',
    { signal }
  );
  return parseConferenceConfiguration(getConfigurationPayload(data));
};

export const saveConferenceConfiguration = async (
  input: ConferenceConfigurationInput
): Promise<ConferenceConfiguration> => {
  const { data } = await apiClient.put<unknown>(
    '/conferences/configuration/',
    input
  );
  const configuration = parseConferenceConfiguration(
    getConfigurationPayload(data)
  );
  if (!configuration) {
    throw new Error('El servidor no devolvió la conferencia guardada.');
  }
  return configuration;
};

export const getConferenceApiErrorMessage = (error: unknown): string => {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error
      ? error.message
      : 'No se pudo guardar la configuración de la conferencia.';
  }

  const responseData: unknown = error.response?.data;
  if (isRecord(responseData)) {
    const detail = responseData.detail;
    if (typeof detail === 'string') return detail;

    for (const value of Object.values(responseData)) {
      if (typeof value === 'string') return value;
      if (Array.isArray(value)) {
        const messages = value.filter(
          (item): item is string => typeof item === 'string'
        );
        if (messages.length > 0) return messages.join(' · ');
      }
    }
  }

  if (!error.response) {
    return 'No pudimos conectar con el servidor. Verifica tu conexión e inténtalo de nuevo.';
  }
  if (error.response.status === 401) {
    return 'Inicia sesión con una cuenta ADMIN para configurar la conferencia.';
  }
  if (error.response.status === 403) {
    return 'Solo un administrador puede configurar la conferencia.';
  }
  if (error.response.status === 404) {
    return 'La configuración de conferencias todavía no está disponible en el servidor.';
  }
  return 'No pudimos guardar la configuración. Inténtalo de nuevo más tarde.';
};
