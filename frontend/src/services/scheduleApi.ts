import axios from 'axios';
import { apiClient } from './api';
import { getArticleApiErrorMessage } from './articlesApi';
import type {
  ScheduleGenerateConfiguration,
  ScheduleGenerateRequest,
  ScheduleGenerateResponse,
} from '../types/schedule';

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

export const getScheduleApiErrorMessage = (error: unknown): string => {
  if (axios.isAxiosError(error) && error.response?.status === 409) {
    return 'La agenda contiene sesiones publicadas y no puede regenerarse.';
  }
  return getArticleApiErrorMessage(error);
};
