import type { ScheduleGenerateResponse } from '../../types/schedule';

export interface ScheduleResultState {
  schedule: ScheduleGenerateResponse | null;
  requestError: string | null;
}

export type ScheduleResultAction =
  | { type: 'request-started' }
  | { type: 'request-succeeded'; schedule: ScheduleGenerateResponse }
  | { type: 'request-failed'; message: string };

export const scheduleResultReducer = (
  state: ScheduleResultState,
  action: ScheduleResultAction
): ScheduleResultState => {
  switch (action.type) {
    case 'request-started':
      return { ...state, requestError: null };
    case 'request-succeeded':
      return { schedule: action.schedule, requestError: null };
    case 'request-failed':
      return { ...state, requestError: action.message };
  }
};
