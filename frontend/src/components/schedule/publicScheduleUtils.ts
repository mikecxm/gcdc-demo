import type {
  PublicScheduleResponse,
  PublicScheduleSession,
} from '../../types/publicSchedule';

export type PublicScheduleViewState =
  | 'loading'
  | 'error'
  | 'unpublished'
  | 'published-empty'
  | 'published-with-sessions';

export const getPublicScheduleViewState = (
  isLoading: boolean,
  error: string | null,
  schedule: PublicScheduleResponse | null
): PublicScheduleViewState => {
  if (isLoading) return 'loading';
  if (error || !schedule) return 'error';
  if (schedule.publication.status === 'unpublished') return 'unpublished';
  return schedule.total_sessions === 0 ? 'published-empty' : 'published-with-sessions';
};

export const filterPublicScheduleSessions = (
  sessions: PublicScheduleSession[],
  day: string | null,
  roomId: number | null
) =>
  sessions.filter(
    (session) =>
      (day === null || session.date === day) &&
      (roomId === null || session.room.id === roomId)
  );
