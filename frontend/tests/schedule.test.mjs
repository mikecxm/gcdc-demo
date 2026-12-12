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
let getScheduleMoveConflict;
let getScheduleTimeSlots;
let getWeekdayDates;
let moveScheduleSession;
let createDemoWorkspace;
let readScheduleWorkspace;
let saveScheduleWorkspace;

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
  ({
    getScheduleMoveConflict,
    getScheduleTimeSlots,
    getWeekdayDates,
    moveScheduleSession,
  } = await vite.ssrLoadModule(
    '/src/components/schedule/scheduleBoardUtils.ts'
  ));
  ({ createDemoWorkspace } = await vite.ssrLoadModule(
    '/src/components/schedule/scheduleDemo.ts'
  ));
  ({ readScheduleWorkspace, saveScheduleWorkspace } = await vite.ssrLoadModule(
    '/src/components/schedule/scheduleWorkspaceStorage.ts'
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

test('schedule board detects room and speaker overlaps before moving a session', () => {
  const moving = {
    id: 1,
    articulo_id: 10,
    titulo_articulo: 'Artículo uno',
    linea_tematica: 'Sistemas',
    autor_responsable: 'Ana',
    sala_id: 1,
    nombre_sala: 'Sala A',
    dia_semana: '2026-12-07',
    hora_inicio: '08:00:00',
    hora_fin: '08:45:00',
    agenda_publicada: false,
  };
  const sameSpeaker = {
    ...moving,
    id: 2,
    articulo_id: 11,
    sala_id: 2,
    nombre_sala: 'Sala B',
    hora_inicio: '09:00:00',
    hora_fin: '09:45:00',
  };
  const sameRoom = {
    ...sameSpeaker,
    id: 3,
    autor_responsable: 'Luis',
    sala_id: 1,
    nombre_sala: 'Sala A',
  };

  assert.match(
    getScheduleMoveConflict(
      moving,
      { day: '2026-12-07', roomId: 3, startTime: '09:15:00' },
      [moving, sameSpeaker]
    ),
    /Ana ya tiene otra ponencia/
  );
  assert.match(
    getScheduleMoveConflict(
      moving,
      { day: '2026-12-07', roomId: 1, startTime: '09:15:00' },
      [moving, sameRoom]
    ),
    /Sala A ya tiene una ponencia/
  );

  const moved = moveScheduleSession(moving, {
    day: '2026-12-08',
    roomId: 2,
    startTime: '10:30:00',
  });
  assert.equal(moved.dia_semana, '2026-12-08');
  assert.equal(moved.sala_id, 2);
  assert.equal(moved.hora_inicio, '10:30:00');
  assert.equal(moved.hora_fin, '11:15:00');
});

test('schedule board builds weekdays and skips lunch-overlapping slots', () => {
  assert.deepEqual(getWeekdayDates(validConfiguration), [
    '2026-12-07',
    '2026-12-08',
    '2026-12-09',
    '2026-12-10',
    '2026-12-11',
  ]);
  const times = getScheduleTimeSlots(validConfiguration);
  assert.ok(times.includes('11:00:00'));
  assert.ok(!times.includes('11:45:00'));
  assert.ok(!times.includes('12:30:00'));
  assert.ok(times.includes('13:15:00'));
});

test('demo schedule spans weekdays and includes a reproducible speaker collision', () => {
  const demo = createDemoWorkspace(new Date(2026, 11, 12, 12));
  const sessions = demo.sessions;

  assert.equal(demo.source, 'demo');
  assert.equal(demo.configuration.fecha_inicio_evento_lunes, '2026-12-14');
  assert.equal(demo.schedule.schedule_matrix.length, 5);
  assert.equal(demo.schedule.schedule_matrix[0].salas.length, 3);
  assert.ok(sessions.length >= 50);
  assert.ok(sessions.every((item) => {
    const startMinutes =
      Number(item.hora_inicio.slice(0, 2)) * 60 +
      Number(item.hora_inicio.slice(3, 5));
    const endMinutes = startMinutes + 45;
    const expectedEnd = `${String(Math.floor(endMinutes / 60)).padStart(2, '0')}:${String(endMinutes % 60).padStart(2, '0')}:00`;
    return item.hora_fin === expectedEnd;
  }));

  const anaSessions = sessions.filter(
    (item) =>
      item.autor_responsable === 'Ana María Torres' &&
      item.dia_semana === '2026-12-14'
  );
  assert.equal(anaSessions.length, 2);
  assert.notEqual(anaSessions[0].hora_inicio, anaSessions[1].hora_inicio);
  assert.equal(
    sessions.some(
      (item) =>
        item.dia_semana === '2026-12-14' &&
        item.sala_id === 103 &&
        item.hora_inicio === '09:30:00'
    ),
    false
  );
  assert.match(
    getScheduleMoveConflict(
      anaSessions[0],
      { day: '2026-12-14', roomId: 103, startTime: '09:30:00' },
      sessions
    ),
    /Ana María Torres ya tiene otra ponencia/
  );
});

test('schedule workspace survives reload through sessionStorage', () => {
  const previousWindow = globalThis.window;
  const values = new Map();
  globalThis.window = {
    sessionStorage: {
      getItem: (key) => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
    },
  };

  try {
    const workspace = createDemoWorkspace(new Date(2026, 11, 12, 12));
    const firstSession = workspace.sessions[0];
    const movedSession = moveScheduleSession(firstSession, {
      day: '2026-12-15',
      roomId: 102,
      startTime: '11:00:00',
    });
    workspace.sessions[0] = movedSession;
    workspace.published = true;
    saveScheduleWorkspace(workspace);
    const restored = readScheduleWorkspace();
    assert.deepEqual(restored, workspace);
    assert.equal(restored.sessions[0].dia_semana, '2026-12-15');
    assert.equal(restored.published, true);
  } finally {
    if (previousWindow === undefined) {
      delete globalThis.window;
    } else {
      globalThis.window = previousWindow;
    }
  }
});
