import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

let vite;
let apiClient;
let getFinalSubmission;
let submitFinalSubmission;
let submitPublicationAval;
let getFinalSubmissionPdf;
let activeRole = 'COMITE';

before(async () => {
  globalThis.localStorage = {
    getItem: (key) =>
      key === 'symposia_auth_token'
        ? 'session-token'
        : key === 'symposia_active_role'
          ? activeRole
          : null,
  };
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: 'custom',
  });
  ({ apiClient } = await vite.ssrLoadModule('/src/services/api.ts'));
  ({
    getFinalSubmission,
    submitFinalSubmission,
    submitPublicationAval,
    getFinalSubmissionPdf,
  } = await vite.ssrLoadModule('/src/services/finalSubmissionApi.ts'));
});

after(async () => {
  await vite?.close();
  delete globalThis.localStorage;
});

test('final-submission status uses authenticated article endpoint', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.url, '/articles/12/final-submission/');
    assert.equal(config.headers.Authorization, 'Bearer session-token');
    assert.equal(config.headers.get('X-Active-Role'), 'COMITE');
    return {
      data: { article_id: 12, has_final_submission: false },
      status: 200,
      headers: {},
      config,
    };
  };

  const result = await getFinalSubmission(12);
  assert.equal(result.article_id, 12);
  assert.equal(result.has_final_submission, false);
});

test('final upload sends exact multipart fields to final-submission endpoint', async () => {
  activeRole = 'AUTOR';
  const finalPdf = new Blob(['%PDF-1.4\nfinal'], { type: 'application/pdf' });
  const copyrightPdf = new Blob(['%PDF-1.4\ncopyright'], { type: 'application/pdf' });

  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.url, '/articles/12/final-submission/');
    assert.equal(config.method, 'post');
    assert.equal(config.headers.get('X-Active-Role'), 'AUTOR');
    assert.ok(config.data instanceof FormData);
    assert.deepEqual([...config.data.keys()].sort(), ['copyright_pdf', 'final_pdf']);
    assert.equal(await config.data.get('final_pdf').text(), '%PDF-1.4\nfinal');
    assert.equal(await config.data.get('copyright_pdf').text(), '%PDF-1.4\ncopyright');
    return {
      data: { article_id: 12, article_status: 'AVAL_PRESENTACION' },
      status: 201,
      headers: {},
      config,
    };
  };

  try {
    await submitFinalSubmission(12, finalPdf, copyrightPdf);
  } finally {
    activeRole = 'COMITE';
  }
});

test('publication approval sends article id and explicit approval decision', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.url, '/reviews/publication-aval/');
    assert.deepEqual(JSON.parse(config.data), { article_id: 12, is_approved: false });
    assert.equal(config.headers.get('X-Active-Role'), 'COMITE');
    return {
      data: { id: 2, article_id: 12, is_approved: false },
      status: 201,
      headers: {},
      config,
    };
  };

  const result = await submitPublicationAval({ article_id: 12, is_approved: false });
  assert.equal(result.is_approved, false);
});

test('final and copyright downloads use their protected endpoints and version number', async () => {
  for (const [document, endpoint] of [
    ['final', '/articles/12/pdf/'],
    ['copyright', '/articles/12/copyright-pdf/'],
  ]) {
    apiClient.defaults.adapter = async (config) => {
      assert.equal(config.url, endpoint);
      assert.equal(config.responseType, 'blob');
      assert.deepEqual(config.params, { version_number: 3 });
      return {
        data: new Blob(['%PDF-1.4\nvalid'], { type: 'application/pdf' }),
        status: 200,
        headers: {},
        config,
      };
    };
    const blob = await getFinalSubmissionPdf(12, 3, document);
    assert.equal(blob.type, 'application/pdf');
  }
});
