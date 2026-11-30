import type { ArticleStatus } from './article';

export interface FinalSubmissionVersion {
  id: number;
  version_number: number;
  stage: string;
  uploaded_at: string;
  has_final_pdf: boolean;
  has_copyright_pdf: boolean;
}

export interface FinalSubmissionDownloadUrls {
  final_pdf: string;
  copyright_pdf: string;
}

export interface PublicationApproval {
  is_approved: boolean;
  approved_at: string | null;
  version_id: number;
}

export interface FinalSubmissionStatus {
  article_id: number;
  article_status: ArticleStatus;
  publication_version_deadline: string | null;
  publication_available_from: string | null;
  has_final_submission: boolean;
  version: FinalSubmissionVersion | null;
  download_urls: FinalSubmissionDownloadUrls | null;
  publication_approval: PublicationApproval | null;
}

export interface FinalSubmissionResponse {
  article_id: number;
  article_status: ArticleStatus;
  version: FinalSubmissionVersion;
  download_urls: FinalSubmissionDownloadUrls;
}

export interface PublicationAvalPayload {
  article_id: number;
  is_approved: boolean;
}

export interface PublicationAvalResponse {
  id: number;
  article_id: number;
  version_id: number;
  is_approved: boolean;
  approved_at: string | null;
  article_status: ArticleStatus;
}
