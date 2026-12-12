import type {
  ScheduleGenerateConfiguration,
  ScheduleGenerateResponse,
  ScheduleSession,
} from '../../types/schedule';
import type { ScheduleWorkspaceSnapshot } from './scheduleWorkspaceStorage';

const rooms = [
  { id: 101, name: 'Auditorio Principal', capacity: 250 },
  { id: 102, name: 'Sala A - Ingeniería', capacity: 80 },
  { id: 103, name: 'Sala B - Innovación', capacity: 80 },
];

const sessionTimes = ['08:00:00', '09:30:00', '13:00:00', '14:30:00'];

const speakers = [
  'Carlos Méndez',
  'Valentina Rojas',
  'Santiago Herrera',
  'Camila Ortiz',
  'Mateo Salazar',
  'Laura Cárdenas',
  'Andrés Molina',
  'Isabella Castro',
  'Daniela Pardo',
  'Felipe Ramírez',
  'Mariana Gil',
  'Juan Esteban Ruiz',
  'Sofía Restrepo',
  'Nicolás Ospina',
  'Gabriela Torres',
  'David Valencia',
  'Paula Andrea León',
  'Samuel Vargas',
  'Manuela Gómez',
  'Tomás Arango',
];

const topics = [
  'Inteligencia Artificial',
  'Ingeniería de Software',
  'Innovación y Emprendimiento',
  'Ciencia de Datos',
  'Sistemas y Redes',
];

const titles = [
  'Modelos responsables para sistemas inteligentes',
  'Arquitecturas resilientes para servicios académicos',
  'Analítica de datos aplicada a ciudades sostenibles',
  'Nuevas estrategias de aprendizaje colaborativo',
  'Seguridad y privacidad en plataformas distribuidas',
  'Prototipado rápido para innovación social',
  'Visualización de datos para la toma de decisiones',
  'Automatización confiable de procesos de software',
  'Tecnologías emergentes para comunidades rurales',
  'Evaluación de modelos predictivos en escenarios reales',
];

const formatDate = (date: Date): string =>
  [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
  ].join('-');

const getNextMonday = (today: Date): Date => {
  const monday = new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate(),
    12
  );
  const offset = (8 - monday.getDay()) % 7;
  monday.setDate(monday.getDate() + offset);
  return monday;
};

const buildConfiguration = (today: Date): ScheduleGenerateConfiguration => {
  const monday = getNextMonday(today);
  const friday = new Date(monday);
  friday.setDate(friday.getDate() + 4);

  return {
    fecha_inicio_evento_lunes: formatDate(monday),
    fecha_fin_evento_viernes: formatDate(friday),
    duracion_ponencia_minutos: 45,
    hora_inicio_jornada: '08:00',
    hora_fin_jornada: '17:00',
    hora_inicio_almuerzo: '12:00',
    hora_fin_almuerzo: '13:00',
    salas: rooms.map(({ name, capacity }) => ({
      nombre_sala: name,
      capacidad: capacity,
    })),
  };
};

const buildDemoSessions = (configuration: ScheduleGenerateConfiguration) => {
  const sessions: ScheduleSession[] = [];
  const cursor = new Date(
    `${configuration.fecha_inicio_evento_lunes}T12:00:00`
  );
  let id = 1;
  let articleOffset = 0;

  for (let dayIndex = 0; dayIndex < 5; dayIndex += 1) {
    const day = formatDate(cursor);
    for (let roomIndex = 0; roomIndex < rooms.length; roomIndex += 1) {
      for (let timeIndex = 0; timeIndex < sessionTimes.length; timeIndex += 1) {
        if (dayIndex === 0 && roomIndex === 2 && timeIndex === 1) continue;

        const room = rooms[roomIndex];
        const start = sessionTimes[timeIndex];
        const startMinutes =
          Number(start.slice(0, 2)) * 60 + Number(start.slice(3, 5));
        const endMinutes = startMinutes + 45;
        const end = `${String(Math.floor(endMinutes / 60)).padStart(2, '0')}:${String(endMinutes % 60).padStart(2, '0')}:00`;
        const isFirstAnaTalk = dayIndex === 0 && roomIndex === 0 && timeIndex === 0;
        const isSecondAnaTalk = dayIndex === 0 && roomIndex === 1 && timeIndex === 1;
        const speakerIndex =
          (dayIndex * 12 + roomIndex * 4 + timeIndex) % speakers.length;

        sessions.push({
          id,
          articulo_id: 5000 + id,
          titulo_articulo: titles[articleOffset % titles.length],
          linea_tematica: topics[(dayIndex + roomIndex + timeIndex) % topics.length],
          autor_responsable: isFirstAnaTalk || isSecondAnaTalk
            ? 'Ana María Torres'
            : speakers[speakerIndex],
          sala_id: room.id,
          nombre_sala: room.name,
          dia_semana: day,
          hora_inicio: start,
          hora_fin: end,
          agenda_publicada: false,
        });
        id += 1;
        articleOffset += 1;
      }
    }
    cursor.setDate(cursor.getDate() + 1);
  }

  return sessions;
};

export const createDemoWorkspace = (
  today = new Date()
): ScheduleWorkspaceSnapshot => {
  const configuration = buildConfiguration(today);
  const sessions = buildDemoSessions(configuration);
  const cursor = new Date(
    `${configuration.fecha_inicio_evento_lunes}T12:00:00`
  );
  const scheduleMatrix: ScheduleGenerateResponse['schedule_matrix'] = [];

  for (let dayIndex = 0; dayIndex < 5; dayIndex += 1) {
    const day = formatDate(cursor);
    scheduleMatrix.push({
      dia_semana: day,
      salas: rooms.map((room) => ({
        nombre_sala: room.name,
        sesiones: sessions.filter(
          (session) =>
            session.dia_semana === day && session.sala_id === room.id
        ),
      })),
    });
    cursor.setDate(cursor.getDate() + 1);
  }

  const thematicCounts = new Map<string, number>();
  sessions.forEach((session) => {
    thematicCounts.set(
      session.linea_tematica,
      (thematicCounts.get(session.linea_tematica) ?? 0) + 1
    );
  });
  const schedule: ScheduleGenerateResponse = {
    config_id: 0,
    execution_time_seconds: 0,
    total_eligible_articles: sessions.length,
    scheduled_count: sessions.length,
    unscheduled_count: 0,
    unscheduled_articles: [],
    thematic_line_summary: [...thematicCounts.entries()].map(
      ([thematic_line, scheduled_count]) => ({
        thematic_line,
        scheduled_count,
      })
    ),
    schedule_matrix: scheduleMatrix,
  };

  return {
    source: 'demo',
    schedule,
    configuration,
    sessions,
    published: false,
  };
};
