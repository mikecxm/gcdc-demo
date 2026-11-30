import { apiClient } from './api';
import type {
  FinalSubmissionResponse,
  FinalSubmissionStatus,
  PublicationAvalPayload,
  PublicationAvalResponse,
} from '../types/finalSubmission';

export const getFinalSubmission = async (
  articleId: number,
  signal?: AbortSignal
): Promise<FinalSubmissionStatus> => {
  const { data } = await apiClient.get<FinalSubmissionStatus>(
    `/articles/${articleId}/final-submission/`,
    { signal }
  );
  return data;
};

export const submitFinalSubmission = async (
  articleId: number,
  finalPdf: File,
  copyrightPdf: File
): Promise<FinalSubmissionResponse> => {
  const formData = new FormData();
  formData.append('final_pdf', finalPdf);
  formData.append('copyright_pdf', copyrightPdf);

  const { data } = await apiClient.post<FinalSubmissionResponse>(
    `/articles/${articleId}/final-submission/`,
    formData
  );
  return data;
};

export const submitPublicationAval = async (
  payload: PublicationAvalPayload
): Promise<PublicationAvalResponse> => {
  const { data } = await apiClient.post<PublicationAvalResponse>(
    '/reviews/publication-aval/',
    payload
  );
  return data;
};

export const getFinalSubmissionPdf = async (
  articleId: number,
  versionNumber: number,
  document: 'final' | 'copyright'
): Promise<Blob> => {
  const endpoint =
    document === 'final'
      ? `/articles/${articleId}/pdf/`
      : `/articles/${articleId}/copyright-pdf/`;
  const { data } = await apiClient.get<Blob>(endpoint, {
    responseType: 'blob',
    params: { version_number: versionNumber },
  });

  if (
    data.type.split(';')[0] !== 'application/pdf' ||
    (await data.slice(0, 5).text()) !== '%PDF-'
  ) {
    throw new Error('El servidor no devolvió un documento PDF válido.');
  }
  return data;
};
