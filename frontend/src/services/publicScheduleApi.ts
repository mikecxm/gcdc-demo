import { apiClient } from './api';
import { getArticleApiErrorMessage } from './articlesApi';
import type {
  PublicScheduleFilters,
  PublicScheduleResponse,
} from '../types/publicSchedule';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const isRoom = (value: unknown): boolean =>
  isRecord(value) &&
  Number.isSafeInteger(value.id) &&
  typeof value.name === 'string';

const isAuthor = (value: unknown): boolean =>
  isRecord(value) &&
  typeof value.name === 'string' &&
  typeof value.affiliation === 'string' &&
  (value.role === 'responsible' || value.role === 'coauthor');

const isSession = (value: unknown): boolean => {
  if (!isRecord(value) || !isRecord(value.paper)) return false;

  const paper = value.paper;
  if (!isRecord(paper.pdf)) return false;
  const pdf = paper.pdf;
  return (
    Number.isSafeInteger(value.session_id) &&
    typeof value.date === 'string' &&
    typeof value.start_time === 'string' &&
    typeof value.end_time === 'string' &&
    isRoom(value.room) &&
    typeof paper.title === 'string' &&
    typeof paper.thematic_line === 'string' &&
    typeof paper.abstract === 'string' &&
    Array.isArray(paper.keywords) &&
    paper.keywords.every((keyword) => typeof keyword === 'string') &&
    Array.isArray(paper.authors) &&
    paper.authors.every(isAuthor) &&
    typeof pdf.available === 'boolean' &&
    (pdf.download_url === null || typeof pdf.download_url === 'string') &&
    (pdf.available
      ? typeof pdf.download_url === 'string' && pdf.download_url.trim().length > 0
      : pdf.download_url === null)
  );
};

const isPublicScheduleResponse = (value: unknown): value is PublicScheduleResponse => {
  if (!isRecord(value) || !isRecord(value.publication) || !isRecord(value.filters)) {
    return false;
  }

  const publication = value.publication;
  const publicationIsValid =
    publication.status === 'published'
      ? (publication.published_at === null ||
          typeof publication.published_at === 'string') &&
        Number.isSafeInteger(publication.version)
      : publication.status === 'unpublished' &&
        publication.published_at === null &&
        publication.version === null;

  return (
    publicationIsValid &&
    (value.filters.day === null || typeof value.filters.day === 'string') &&
    (value.filters.room_id === null || Number.isSafeInteger(value.filters.room_id)) &&
    Array.isArray(value.available_days) &&
    value.available_days.every((day) => typeof day === 'string') &&
    Array.isArray(value.available_rooms) &&
    value.available_rooms.every(isRoom) &&
    typeof value.total_sessions === 'number' &&
    Number.isSafeInteger(value.total_sessions) &&
    value.total_sessions >= 0 &&
    Array.isArray(value.sessions) &&
    value.sessions.every(isSession)
  );
};

export const getPublicSchedule = async (
  filters: PublicScheduleFilters = {},
  signal?: AbortSignal
): Promise<PublicScheduleResponse> => {
  const params = {
    ...(filters.day ? { day: filters.day } : {}),
    ...(filters.room_id !== undefined ? { room_id: filters.room_id } : {}),
  };
  const response = await apiClient.get<unknown>('/schedule/public/', {
    params,
    signal,
  });

  if (!isPublicScheduleResponse(response.data)) {
    throw new Error('El servidor devolvió un formato de agenda pública no válido.');
  }

  return response.data;
};

export const getPublicScheduleApiErrorMessage = (error: unknown): string =>
  getArticleApiErrorMessage(error);
