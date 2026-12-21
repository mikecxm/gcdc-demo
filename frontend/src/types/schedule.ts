export interface ScheduleRoomInput {
  nombre_sala: string;
  capacidad: number;
}

export interface ScheduleGenerateRequest {
  config_id?: number;
  fecha_inicio_evento_lunes: string;
  fecha_fin_evento_viernes: string;
  duracion_ponencia_minutos: number;
  hora_inicio_jornada: string;
  hora_fin_jornada: string;
  hora_inicio_almuerzo: string;
  hora_fin_almuerzo: string;
  salas: ScheduleRoomInput[];
}

export type ScheduleGenerateConfiguration = Omit<ScheduleGenerateRequest, 'config_id'>;

export interface ScheduleUnscheduledArticle {
  article_id: number;
  title: string;
  thematic_line: string;
  reason: string;
}

export interface ScheduleThematicLineSummary {
  thematic_line: string;
  scheduled_count: number;
}

export interface ScheduleSession {
  id: number;
  articulo_id: number;
  titulo_articulo: string;
  linea_tematica: string;
  autor_responsable: string;
  sala_id: number;
  nombre_sala: string;
  dia_semana: string;
  hora_inicio: string;
  hora_fin: string;
  agenda_publicada: boolean;
}

export interface ScheduleMatrixRoom {
  sala_id: number;
  nombre_sala: string;
  sesiones: ScheduleSession[];
}

export interface ScheduleMatrixDay {
  dia_semana: string;
  salas: ScheduleMatrixRoom[];
}

export interface ScheduleGenerateResponse {
  config_id: number;
  execution_time_seconds: number;
  total_eligible_articles: number;
  scheduled_count: number;
  unscheduled_count: number;
  unscheduled_articles: ScheduleUnscheduledArticle[];
  thematic_line_summary: ScheduleThematicLineSummary[];
  schedule_matrix: ScheduleMatrixDay[];
}
