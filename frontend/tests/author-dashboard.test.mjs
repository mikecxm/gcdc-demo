import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

let vite;
let apiClient;
let getAuthorDashboard;
let validateAuthorDashboard;

const response = {
  generated_at: '2026-12-16T18:00:00Z',
  articles: [
    {
      id: 101,
      title: 'Artículo de prueba',
      status: 'ACEPTADO',
      submitted_at: '2026-12-01T10:00:00Z',
      current_stage: 'Corrección',
      timeline: [
        { id: 'submission', label: 'Postulación', date: '2026-12-01T10:00:00Z', status: 'COMPLETED' },
        { id: 'evaluation', label: 'Evaluación', date: '2026-12-10T10:00:00Z', status: 'COMPLETED' },
        { id: 'correction', label: 'Corrección', date: null, status: 'CURRENT' },
      ],
      deadlines: {
        corrected_version: { due_at: '2026-12-20T23:59:00Z', completed_at: null },
        final_submission: { due_at: null, completed_at: null },
      },
      evaluation: {
        originality: { score: 8, max_score: 10 },
        technical_quality: { score: 9, max_score: 10 },
        relevance: { score: 7, max_score: 10 },
      },
      feedback: [
        { id: 1, message: 'Se recomienda ampliar la discusión.', created_at: '2026-12-11T10:00:00Z' },
      ],
      permissions: {
        can_submit_correction: true,
        can_submit_final: false,
      },
    },
  ],
};

before(async () => {
  globalThis.localStorage = {
    getItem: (key) =>
      key === 'symposia_auth_token'
        ? 'session-token'
        : key === 'symposia_active_role'
          ? 'AUTOR'
          : null,
  };

  vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: 'custom',
  });

  ({ apiClient } = await vite.ssrLoadModule('/src/services/api.ts'));
  ({ getAuthorDashboard, validateAuthorDashboard } =
    await vite.ssrLoadModule('/src/services/authorDashboardApi.ts'));
});

after(async () => {
  await vite?.close();
  delete globalThis.localStorage;
});

test('consulta el endpoint autenticado y valida la respuesta', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.method, 'get');
    assert.equal(config.url, '/analytics/author-dashboard/');
    assert.equal(config.headers.Authorization, 'Bearer session-token');
    assert.equal(config.headers.get('X-Active-Role'), 'AUTOR');

    return {
      data: response,
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
  };

  assert.deepEqual(await getAuthorDashboard(), response);
});

test('valida datos del artículo, cronología, evaluación y permisos', () => {
  const article = validateAuthorDashboard(response).articles[0];

  assert.equal(article.id, 101);
  assert.equal(article.status, 'ACEPTADO');
  assert.equal(article.timeline.length, 3);
  assert.equal(article.evaluation.originality.score, 8);
  assert.equal(article.evaluation.technical_quality.score, 9);
  assert.equal(article.evaluation.relevance.score, 7);
  assert.equal(article.feedback.length, 1);
  assert.equal(article.permissions.can_submit_correction, true);
});

test('acepta un dashboard vacío y artículos sin dictamen oficial', () => {
  assert.deepEqual(
    validateAuthorDashboard({ generated_at: response.generated_at, articles: [] }).articles,
    []
  );

  const result = validateAuthorDashboard({
    ...response,
    articles: [{ ...response.articles[0], evaluation: null }],
  });

  assert.equal(result.articles[0].evaluation, null);
});

test('rechaza identificadores de artículos duplicados', () => {
  assert.throws(() =>
    validateAuthorDashboard({
      ...response,
      articles: [response.articles[0], response.articles[0]],
    })
  );
});

test('rechaza puntuaciones fuera de escala', () => {
  assert.throws(() =>
    validateAuthorDashboard({
      ...response,
      articles: [{
        ...response.articles[0],
        evaluation: {
          ...response.articles[0].evaluation,
          originality: { score: 12, max_score: 10 },
        },
      }],
    })
  );
});

test('rechaza estados de cronología inválidos', () => {
  assert.throws(() =>
    validateAuthorDashboard({
      ...response,
      articles: [{
        ...response.articles[0],
        timeline: [{ id: 'invalid', label: 'Evento', date: null, status: 'UNKNOWN' }],
      }],
    })
  );
});

test('rechaza estados editoriales desconocidos', () => {
  assert.throws(() =>
    validateAuthorDashboard({
      ...response,
      articles: [{ ...response.articles[0], status: 'PUBLICADO' }],
    })
  );
});
