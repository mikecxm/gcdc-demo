import type { ArticleStatus } from './article';

export type PresentationAvalDecision = 'AVALADO' | 'NO_AVALADO';

export interface PresentationAvalVersion {
  id: number;
  version_number: number;
  stage: string;
  uploaded_at: string;
}

export interface PresentationAvalVote {
  id: number;
  reviewer_name: string;
  decision: PresentationAvalDecision;
  comments: string;
  recorded_at: string | null;
}

export interface MyPresentationAval {
  id: number;
  decision: PresentationAvalDecision;
  comments: string;
  recorded_at: string | null;
  version_id: number | null;
}

export interface PresentationAvalSummary {
  article_id: number;
  article_title: string;
  article_status: ArticleStatus;
  is_enabled: boolean;
  presentation_version_deadline: string | null;
  is_deadline_expired: boolean;
  initial_version: PresentationAvalVersion | null;
  corrected_version: PresentationAvalVersion | null;
  has_corrected_version: boolean;
  total_reviewers: number;
  approved_count: number;
  rejected_count: number;
  pending_count: number;
  my_approval: MyPresentationAval | null;
  approvals: PresentationAvalVote[];
}

export interface SubmitPresentationAvalPayload {
  article_id: number;
  decision: PresentationAvalDecision;
  comments: string;
}

export interface SubmitPresentationAvalResponse {
  id: number;
  article_id: number;
  version_id: number;
  decision: PresentationAvalDecision;
  comments: string;
  recorded_at: string;
  article_status: ArticleStatus;
  approved_count: number;
  rejected_count: number;
  total_reviewers: number;
}
