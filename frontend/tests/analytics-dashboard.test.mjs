import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

let vite;
let apiClient;
let getAdminDashboardAnalytics;
let getAdminDashboardMetrics;
let validateAdminDashboardAnalytics;

const response = {
  generated_at: '2026-12-16T18:00:00Z',
  editorial_status_distribution: [
    { status: 'POSTULADO', count: 2 },
    { status: 'EN_REVISION', count: 1 },
    { status: 'ACEPTADO', count: 3 },
    { status: 'RECHAZADO', count: 1 },
    { status: 'AVAL_PRESENTACION', count: 1 },
    { status: 'AVAL_PUBLICACION', count: 1 },
    { status: 'DESHABILITADO', count: 2 },
  ],
  articles_by_thematic_line: [
    {
      thematic_line_id: 17,
      thematic_line: 'Línea recibida del backend',
      postulated_count: 2,
      accepted_count: 5,
    },
  ],
  evaluation_progress: {
    expected_total: 9,
    completed_total: 5,
  },
};

before(async () => {
  globalThis.localStorage = {
    getItem: (key) =>
      key === 'symposia_auth_token'
        ? 'session-token'
        : key === 'symposia_active_role'
          ? 'COMITE'
          : null,
  };
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: 'custom',
  });
  ({ apiClient } = await vite.ssrLoadModule('/src/services/api.ts'));
  ({
    getAdminDashboardAnalytics,
    getAdminDashboardMetrics,
    validateAdminDashboardAnalytics,
  } = await vite.ssrLoadModule('/src/services/analyticsApi.ts'));
});

after(async () => {
  await vite?.close();
  delete globalThis.localStorage;
});

test('authenticated dashboard request uses the expected endpoint and validates response', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.method, 'get');
    assert.equal(config.url, '/analytics/admin-dashboard/');
    assert.match(
      `${new URL(config.baseURL).pathname}${config.url}`,
      /\/api\/v1\/analytics\/admin-dashboard\/$/
    );
    assert.equal(config.headers.Authorization, 'Bearer session-token');
    assert.equal(config.headers.get('X-Active-Role'), 'COMITE');
    return {
      data: response,
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
  };

  assert.deepEqual(await getAdminDashboardAnalytics(), response);
});

test('dashboard metrics derive acceptance and evaluation progress without counting disabled articles as active', () => {
  const validated = validateAdminDashboardAnalytics(response);
  const metrics = getAdminDashboardMetrics(validated);

  assert.equal(metrics.postulatedArticles, 2);
  assert.equal(metrics.acceptedArticles, 5);
  assert.equal(metrics.acceptanceRate, 5 / 6);
  assert.equal(metrics.completedEvaluations, 5);
  assert.equal(metrics.pendingEvaluations, 4);
  assert.equal(metrics.expectedEvaluations, 9);
  assert.equal(metrics.evaluationCompletionRate, 5 / 9);
  assert.equal(metrics.statusCounts.DESHABILITADO, 2);
});

test('missing status rows and zero counts produce safe zero metrics', () => {
  const emptyResponse = validateAdminDashboardAnalytics({
    generated_at: response.generated_at,
    editorial_status_distribution: [],
    articles_by_thematic_line: [],
    evaluation_progress: { expected_total: 0, completed_total: 0 },
  });
  const metrics = getAdminDashboardMetrics(emptyResponse);

  assert.equal(metrics.postulatedArticles, 0);
  assert.equal(metrics.acceptedArticles, 0);
  assert.equal(metrics.acceptanceRate, null);
  assert.equal(metrics.pendingEvaluations, 0);
  assert.equal(metrics.evaluationCompletionRate, 0);
});

test('rejects duplicated lines, unknown editorial states, and incoherent totals', () => {
  assert.throws(
    () =>
      validateAdminDashboardAnalytics({
        ...response,
        editorial_status_distribution: [
          ...response.editorial_status_distribution,
          { status: 'ACEPTADO', count: 0 },
        ],
      }),
    /distribución editorial del dashboard contiene datos no válidos/
  );
  assert.throws(
    () =>
      validateAdminDashboardAnalytics({
        ...response,
        editorial_status_distribution: [
          ...response.editorial_status_distribution,
          { status: 'PUBLICADO', count: 0 },
        ],
      }),
    /distribución editorial del dashboard contiene datos no válidos/
  );
  assert.throws(
    () =>
      validateAdminDashboardAnalytics({
        ...response,
        evaluation_progress: { expected_total: 4, completed_total: 5 },
      }),
    /completadas superan el total esperado/
  );
  assert.throws(
    () =>
      validateAdminDashboardAnalytics({
        ...response,
        articles_by_thematic_line: [
          ...response.articles_by_thematic_line,
          response.articles_by_thematic_line[0],
        ],
      }),
    /línea temática contiene datos no válidos/
  );
  assert.throws(
    () =>
      validateAdminDashboardAnalytics({
        ...response,
        articles_by_thematic_line: [
          {
            ...response.articles_by_thematic_line[0],
            postulated_count: 1,
          },
        ],
      }),
    /no coinciden con la distribución editorial/
  );
});
