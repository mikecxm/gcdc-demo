import { apiClient } from './api';
import { getArticlePdf } from './articlesApi';
import type {
  PresentationAvalSummary,
  PresentationAvalVersion,
  SubmitPresentationAvalPayload,
  SubmitPresentationAvalResponse,
} from '../types/presentationAval';

export const getPresentationAvalSummary = async (
  articleId: number,
  signal?: AbortSignal
): Promise<PresentationAvalSummary> => {
  const { data } = await apiClient.get<PresentationAvalSummary>(
    `/reviews/articles/${articleId}/presentation-aval/summary/`,
    { signal }
  );
  return data;
};

export const submitArticleCorrection = async (
  articleId: number,
  pdfFile: File
): Promise<PresentationAvalVersion> => {
  const formData = new FormData();
  formData.append('pdf', pdfFile);

  const { data } = await apiClient.post<PresentationAvalVersion>(
    `/articles/${articleId}/submit-correction/`,
    formData
  );
  return data;
};

export const submitPresentationAval = async (
  payload: SubmitPresentationAvalPayload
): Promise<SubmitPresentationAvalResponse> => {
  const { data } = await apiClient.post<SubmitPresentationAvalResponse>(
    '/reviews/presentation-aval/',
    payload
  );
  return data;
};

export { getArticlePdf };
