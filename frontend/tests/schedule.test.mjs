import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

let vite;
let apiClient;
let generateSchedule;
let buildScheduleGenerateRequest;
let getScheduleApiErrorMessage;
let scheduleResultReducer;
let scheduleConfigSchema;

const validConfiguration = {
  fecha_inicio_evento_lunes: '2026-12-07',
  fecha_fin_evento_viernes: '2026-12-11',
  duracion_ponencia_minutos: 45,
  hora_inicio_jornada: '08:00',
  hora_fin_jornada: '18:00',
  hora_inicio_almuerzo: '12:00',
  hora_fin_almuerzo: '13:00',
  salas: [{ nombre_sala: 'Sala A', capacidad: 30 }],
};

before(async () => {
  globalThis.localStorage = {
    getItem: (key) => key === 'symposia_auth_token'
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
    buildScheduleGenerateRequest,
    generateSchedule,
    getScheduleApiErrorMessage,
  } = await vite.ssrLoadModule('/src/services/scheduleApi.ts'));
  ({ scheduleConfigSchema } = await vite.ssrLoadModule(
    '/src/components/schedule/scheduleConfigSchema.ts'
  ));
  ({ scheduleResultReducer } = await vite.ssrLoadModule(
    '/src/components/schedule/scheduleResultState.ts'
  ));
});

after(async () => {
  await vite?.close();
  delete globalThis.localStorage;
});

test('schedule configuration validates weekday dates, hours and room capacity', () => {
  assert.equal(scheduleConfigSchema.safeParse(validConfiguration).success, true);

  const invalidStart = scheduleConfigSchema.safeParse({
    ...validConfiguration,
    fecha_inicio_evento_lunes: '2026-12-06',
  });
  assert.equal(invalidStart.success, false);
  assert.ok(invalidStart.error.issues.some((issue) =>
    issue.path.includes('fecha_inicio_evento_lunes')
  ));

  const lunchOutsideWorkday = scheduleConfigSchema.safeParse({
    ...validConfiguration,
    hora_inicio_almuerzo: '07:00',
  });
  assert.equal(lunchOutsideWorkday.success, false);

  const invalidCapacity = scheduleConfigSchema.safeParse({
    ...validConfiguration,
    salas: [{ nombre_sala: 'Sala A', capacidad: 0 }],
  });
  assert.equal(invalidCapacity.success, false);
});

test('new schedule generation omits config_id and receives the persisted config_id', async () => {
  const responseBody = {
    config_id: 17,
    execution_time_seconds: 0.1,
    total_eligible_articles: 0,
    scheduled_count: 0,
    unscheduled_count: 0,
    unscheduled_articles: [],
    thematic_line_summary: [],
    schedule_matrix: [],
  };
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.method, 'post');
    assert.equal(config.url, '/schedule/generate/');
    const basePath = new URL(config.baseURL).pathname.replace(/\/$/, '');
    assert.equal(`${basePath}${config.url}`, '/api/v1/schedule/generate/');
    assert.equal(config.headers.Authorization, 'Bearer session-token');
    assert.equal(config.headers.get('X-Active-Role'), 'COMITE');
    assert.deepEqual(JSON.parse(config.data), validConfiguration);
    return {
      data: responseBody,
      status: 201,
      statusText: 'Created',
      headers: {},
      config,
    };
  };

  const payload = buildScheduleGenerateRequest(validConfiguration);
  assert.equal(Object.hasOwn(payload, 'config_id'), false);
  const response = await generateSchedule(payload);
  assert.equal(response.config_id, 17);
});

test('regeneration sends the existing config_id and new generation omits it', async () => {
  const configId = 42;
  const expectedResponse = {
    data: { config_id: configId },
    status: 201,
    statusText: 'Created',
    headers: {},
  };
  apiClient.defaults.adapter = async (config) => {
    assert.deepEqual(JSON.parse(config.data), {
      ...validConfiguration,
      config_id: configId,
    });
    return { ...expectedResponse, config };
  };

  const regenerationRequest = buildScheduleGenerateRequest(validConfiguration, configId);
  assert.equal(regenerationRequest.config_id, configId);
  await generateSchedule(regenerationRequest);

  apiClient.defaults.adapter = async (config) => {
    assert.deepEqual(JSON.parse(config.data), validConfiguration);
    return { ...expectedResponse, config };
  };
  const newGenerationRequest = buildScheduleGenerateRequest(validConfiguration);
  assert.equal(Object.hasOwn(newGenerationRequest, 'config_id'), false);
  await generateSchedule(newGenerationRequest);
});

test('HTTP 409 provides the published-sessions regeneration message', async () => {
  apiClient.defaults.adapter = async () => {
    const error = new Error('conflict');
    error.isAxiosError = true;
    error.response = { status: 409, data: { detail: 'backend conflict' } };
    throw error;
  };

  await assert.rejects(
    generateSchedule(buildScheduleGenerateRequest(validConfiguration, 42)),
    (error) => {
      assert.equal(
        getScheduleApiErrorMessage(error),
        'La agenda contiene sesiones publicadas y no puede regenerarse.'
      );
      return true;
    }
  );
});

test('generation errors preserve the current schedule config_id', () => {
  const currentSchedule = {
    config_id: 42,
    execution_time_seconds: 0,
    total_eligible_articles: 0,
    scheduled_count: 0,
    unscheduled_count: 0,
    unscheduled_articles: [],
    thematic_line_summary: [],
    schedule_matrix: [],
  };
  const generated = scheduleResultReducer(
    { schedule: null, requestError: null },
    { type: 'request-succeeded', schedule: currentSchedule }
  );
  assert.equal(generated.schedule.config_id, 42);

  const initialState = { schedule: currentSchedule, requestError: null };
  const started = scheduleResultReducer(initialState, { type: 'request-started' });
  const failed = scheduleResultReducer(started, {
    type: 'request-failed',
    message: 'La agenda contiene sesiones publicadas y no puede regenerarse.',
  });

  assert.equal(failed.schedule.config_id, 42);
  assert.equal(
    failed.requestError,
    'La agenda contiene sesiones publicadas y no puede regenerarse.'
  );
});
