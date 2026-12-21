import axios from 'axios';
import { apiClient } from './api';
import { getArticleApiErrorMessage } from './articlesApi';
import type {
  ScheduleGenerateConfiguration,
  ScheduleGenerateRequest,
  ScheduleGenerateResponse,
  ScheduleSession,
} from '../types/schedule';

export interface ScheduleReassignRequest {
  sala_id: number;
  dia_semana: string;
  hora_inicio: string;
  hora_fin: string;
}

export interface SchedulePublishResponse {
  published: boolean;
  config_id: number;
  published_sessions: number;
}

export const buildScheduleGenerateRequest = (
  configuration: ScheduleGenerateConfiguration,
  configId?: number
): ScheduleGenerateRequest => (
  configId === undefined
    ? { ...configuration }
    : { ...configuration, config_id: configId }
);

export const generateSchedule = async (
  payload: ScheduleGenerateRequest
): Promise<ScheduleGenerateResponse> => {
  const response = await apiClient.post<ScheduleGenerateResponse>(
    '/schedule/generate/',
    payload
  );
  return response.data;
};

export const reassignScheduleSession = async (
  sessionId: number,
  payload: ScheduleReassignRequest
): Promise<ScheduleSession> => {
  const response = await apiClient.patch<ScheduleSession>(
    `/schedule/sessions/${sessionId}/reassign/`,
    payload
  );
  return response.data;
};

export const publishSchedule = async (): Promise<SchedulePublishResponse> => {
  const response = await apiClient.post<SchedulePublishResponse>(
    '/schedule/publish/'
  );
  return response.data;
};

export const getScheduleApiErrorMessage = (error: unknown): string => {
  if (axios.isAxiosError(error) && error.response?.status === 409) {
    return 'La agenda contiene sesiones publicadas y no puede regenerarse.';
  }
  return getArticleApiErrorMessage(error);
};
