import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

let vite;
let apiClient;
let getPublicSchedule;
let getPublicScheduleApiErrorMessage;
let filterPublicScheduleSessions;
let getPublicScheduleViewState;
let SessionItemCard;
let PaperPresentationDetailModal;

const sessionOne = {
  session_id: 1,
  date: '2026-12-14',
  start_time: '09:00:00',
  end_time: '09:45:00',
  room: { id: 2, name: 'Sala A' },
  paper: {
    title: 'Paper A',
    thematic_line: 'Sistemas de Software',
    abstract: 'Resumen público.',
    keywords: ['web', 'software'],
    authors: [
      { name: 'Autora A', affiliation: 'Universidad A', role: 'responsible' },
    ],
    pdf: { available: true, download_url: '/api/v1/schedule/public/sessions/1/paper.pdf' },
  },
};

const sessionTwo = {
  ...sessionOne,
  session_id: 2,
  date: '2026-12-15',
  room: { id: 3, name: 'Sala B' },
  paper: {
    ...sessionOne.paper,
    title: 'Paper B',
    authors: [
      { name: 'Autor B', affiliation: 'Universidad B', role: 'responsible' },
    ],
    pdf: { available: false, download_url: null },
  },
};

const publishedSchedule = {
  publication: {
    status: 'published',
    published_at: '2026-12-10T12:00:00Z',
    version: 1,
  },
  filters: { day: null, room_id: null },
  available_days: ['2026-12-14', '2026-12-15'],
  available_rooms: [
    { id: 2, name: 'Sala A' },
    { id: 3, name: 'Sala B' },
  ],
  total_sessions: 2,
  sessions: [sessionOne, sessionTwo],
};

before(async () => {
  globalThis.localStorage = { getItem: () => null };
  vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: 'custom',
  });
  ({ apiClient } = await vite.ssrLoadModule('/src/services/api.ts'));
  ({ getPublicSchedule, getPublicScheduleApiErrorMessage } = await vite.ssrLoadModule(
    '/src/services/publicScheduleApi.ts'
  ));
  ({ filterPublicScheduleSessions } = await vite.ssrLoadModule(
    '/src/components/schedule/publicScheduleUtils.ts'
  ));
  ({ getPublicScheduleViewState } = await vite.ssrLoadModule(
    '/src/components/schedule/publicScheduleUtils.ts'
  ));
  ({ SessionItemCard } = await vite.ssrLoadModule(
    '/src/components/schedule/SessionItemCard.tsx'
  ));
  ({ PaperPresentationDetailModal } = await vite.ssrLoadModule(
    '/src/components/schedule/PaperPresentationDetailModal.tsx'
  ));
});

after(async () => {
  await vite?.close();
  delete globalThis.localStorage;
});

test('public schedule service uses the endpoint and combines optional day and room filters', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.equal(config.method, 'get');
    assert.equal(config.url, '/schedule/public/');
    assert.deepEqual(config.params, { day: '2026-12-14', room_id: 2 });
    return {
      data: publishedSchedule,
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
  };

  assert.deepEqual(
    await getPublicSchedule({ day: '2026-12-14', room_id: 2 }),
    publishedSchedule
  );
});

test('public schedule service omits filters that were not selected', async () => {
  apiClient.defaults.adapter = async (config) => {
    assert.deepEqual(config.params, {});
    return {
      data: publishedSchedule,
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    };
  };

  await getPublicSchedule();
});

test('invalid API response is rejected rather than replaced with demo content', async () => {
  apiClient.defaults.adapter = async (config) => ({
    data: { message: 'not a schedule' },
    status: 200,
    statusText: 'OK',
    headers: {},
    config,
  });

  await assert.rejects(
    getPublicSchedule(),
    /formato de agenda pública no válido/
  );
});

test('API errors are translated through the shared article API error convention', () => {
  const error = new Error('missing endpoint');
  error.isAxiosError = true;
  error.response = { status: 404, data: { detail: 'No encontramos la información solicitada.' } };
  assert.equal(
    getPublicScheduleApiErrorMessage(error),
    'No encontramos la información solicitada.'
  );
});

test('day filter, room filter and combined filters use the returned session dates and rooms', () => {
  assert.deepEqual(
    filterPublicScheduleSessions(publishedSchedule.sessions, '2026-12-15', null),
    [sessionTwo]
  );
  assert.deepEqual(
    filterPublicScheduleSessions(publishedSchedule.sessions, null, 2),
    [sessionOne]
  );
  assert.deepEqual(
    filterPublicScheduleSessions(publishedSchedule.sessions, '2026-12-14', 3),
    []
  );
});

test('calendar distinguishes loading, errors, unpublished agendas, and published empty agendas', () => {
  const unpublished = {
    ...publishedSchedule,
    publication: { status: 'unpublished', published_at: null, version: null },
    total_sessions: 0,
    sessions: [],
  };
  const publishedEmpty = {
    ...publishedSchedule,
    total_sessions: 0,
    sessions: [],
  };

  assert.equal(getPublicScheduleViewState(true, null, null), 'loading');
  assert.equal(getPublicScheduleViewState(false, 'API unavailable', null), 'error');
  assert.equal(getPublicScheduleViewState(false, null, unpublished), 'unpublished');
  assert.equal(getPublicScheduleViewState(false, null, publishedEmpty), 'published-empty');
  assert.equal(
    getPublicScheduleViewState(false, null, publishedSchedule),
    'published-with-sessions'
  );
});

test('session card is a keyboard-native button that exposes schedule details', () => {
  const markup = renderToStaticMarkup(
    createElement(SessionItemCard, { session: sessionOne, onSelect: () => {} })
  );

  assert.match(markup, /<button[^>]*type="button"/);
  assert.match(markup, /aria-haspopup="dialog"/);
  assert.match(markup, /09:00–09:45/);
  assert.match(markup, /Sala A/);
  assert.match(markup, /Paper A/);
  assert.match(markup, /Autora A/);
  assert.match(markup, /Sistemas de Software/);
});

test('paper modal renders public details and a PDF link only when available', () => {
  const markup = renderToStaticMarkup(
    createElement(PaperPresentationDetailModal, {
      session: sessionOne,
      onClose: () => {},
      ratingSlot: createElement('div', { 'data-hu24-rating-slot': true }),
    })
  );
  const noPdfMarkup = renderToStaticMarkup(
    createElement(PaperPresentationDetailModal, {
      session: sessionTwo,
      onClose: () => {},
    })
  );

  assert.match(markup, /role="dialog"/);
  assert.match(markup, /aria-modal="true"/);
  assert.match(markup, /Paper A/);
  assert.match(markup, /Autora A/);
  assert.match(markup, /Universidad A/);
  assert.match(markup, /Resumen público/);
  assert.match(markup, /Palabras clave/);
  assert.match(markup, /Ver PDF de la ponencia/);
  assert.match(markup, /data-hu24-rating-slot/);
  assert.doesNotMatch(markup, /mailto:|@example|status/);
  assert.doesNotMatch(noPdfMarkup, /Ver PDF de la ponencia/);
});
