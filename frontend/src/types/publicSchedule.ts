export interface PublicScheduleRoom {
  id: number;
  name: string;
}

export interface PublicScheduleAuthor {
  name: string;
  affiliation: string;
  role: 'responsible' | 'coauthor';
}

export interface PublicSchedulePaper {
  title: string;
  thematic_line: string;
  abstract: string;
  keywords: string[];
  authors: PublicScheduleAuthor[];
  pdf: {
    available: boolean;
    download_url: string | null;
  };
}

export interface PublicScheduleSession {
  session_id: number;
  date: string;
  start_time: string;
  end_time: string;
  room: PublicScheduleRoom;
  paper: PublicSchedulePaper;
}

export type PublicSchedulePublication =
  | {
      status: 'published';
      published_at: string | null;
      version: number;
    }
  | {
      status: 'unpublished';
      published_at: null;
      version: null;
    };

export interface PublicScheduleFilters {
  day?: string;
  room_id?: number;
}

export interface PublicScheduleResponse {
  publication: PublicSchedulePublication;
  filters: {
    day: string | null;
    room_id: number | null;
  };
  available_days: string[];
  available_rooms: PublicScheduleRoom[];
  total_sessions: number;
  sessions: PublicScheduleSession[];
}
