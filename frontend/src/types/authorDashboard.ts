import type { ArticleStatus } from './article';

export type AuthorTimelineStatus = 'COMPLETED' | 'CURRENT' | 'PENDING';

export interface AuthorTimelineEvent {
  id: string;
  label: string;
  date: string | null;
  status: AuthorTimelineStatus;
}

export interface AuthorDeadline {
  due_at: string | null;
  completed_at: string | null;
}

export interface AuthorEvaluationDimension {
  score: number;
  max_score: number;
}

export interface AuthorOfficialEvaluation {
  originality: AuthorEvaluationDimension;
  technical_quality: AuthorEvaluationDimension;
  relevance: AuthorEvaluationDimension;
}

export interface AuthorFeedback {
  id: number | string;
  message: string;
  created_at: string;
}

export interface AuthorArticleDashboard {
  id: number;
  title: string;
  status: ArticleStatus;
  submitted_at: string | null;
  current_stage: string;
  timeline: AuthorTimelineEvent[];
  deadlines: {
    corrected_version: AuthorDeadline;
    final_submission: AuthorDeadline;
  };
  evaluation: AuthorOfficialEvaluation | null;
  feedback: AuthorFeedback[];
  permissions: {
    can_submit_correction: boolean;
    can_submit_final: boolean;
  };
}

export interface AuthorDashboardResponse {
  generated_at: string;
  articles: AuthorArticleDashboard[];
}
