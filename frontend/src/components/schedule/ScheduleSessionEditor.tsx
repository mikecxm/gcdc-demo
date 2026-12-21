import { useMemo, useState, type DragEvent } from 'react';
import {
  getScheduleApiErrorMessage,
  publishSchedule,
  reassignScheduleSession,
} from '../../services/scheduleApi';
import type {
  ScheduleGenerateResponse,
  ScheduleSession,
} from '../../types/schedule';

interface ScheduleSessionEditorProps {
  schedule: ScheduleGenerateResponse;
}

interface ScheduleSlot {
  day: string;
  roomId: number;
  roomName: string;
  startTime: string;
  session: ScheduleSession | undefined;
}

const toMinutes = (value: string) => {
  const [hours, minutes] = value.split(':').map(Number);
  return hours * 60 + minutes;
};

const formatTime = (minutes: number) =>
  `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}:00`;

const sessionsFrom = (schedule: ScheduleGenerateResponse) =>
  schedule.schedule_matrix.flatMap((day) =>
    day.salas.flatMap((room) => room.sesiones)
  );

export const ScheduleSessionEditor = ({
  schedule,
}: ScheduleSessionEditorProps) => {
  const initialSessions = useMemo(() => sessionsFrom(schedule), [schedule]);
  const [sessions, setSessions] = useState(initialSessions);
  const [draggedSessionId, setDraggedSessionId] = useState<number | null>(null);
  const [savingSessionId, setSavingSessionId] = useState<number | null>(null);
  const [isPublishing, setIsPublishing] = useState(false);
  const [isPublished, setIsPublished] = useState(
    initialSessions.length > 0 &&
      initialSessions.every((session) => session.agenda_publicada)
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const days = useMemo(
    () => schedule.schedule_matrix.map((day) => day.dia_semana),
    [schedule.schedule_matrix]
  );

  const slotsForDay = (day: string): ScheduleSlot[] => {
    const daySessions = sessions.filter((session) => session.dia_semana === day);
    const rooms =
      schedule.schedule_matrix.find((scheduleDay) => scheduleDay.dia_semana === day)
        ?.salas ?? [];
    const times = [
      ...new Set(
        daySessions.flatMap((session) => [
          session.hora_inicio,
          session.hora_fin,
        ])
      ),
    ].sort();

    return rooms.flatMap((room) =>
      times.map((startTime) => ({
        day,
        roomId: room.sala_id,
        roomName: room.nombre_sala,
        startTime,
        session: daySessions.find(
          (session) =>
            session.sala_id === room.sala_id &&
            session.hora_inicio.slice(0, 5) === startTime.slice(0, 5)
        ),
      }))
    );
  };

  const handleDrop = async (
    event: DragEvent<HTMLDivElement>,
    slot: ScheduleSlot
  ) => {
    event.preventDefault();
    const sessionId = Number(
      event.dataTransfer.getData('text/plain') || draggedSessionId
    );
    const movingSession = sessions.find((session) => session.id === sessionId);
    if (
      !movingSession ||
      isPublished ||
      savingSessionId !== null ||
      (movingSession.sala_id === slot.roomId &&
        movingSession.dia_semana === slot.day &&
        movingSession.hora_inicio.slice(0, 5) === slot.startTime.slice(0, 5))
    ) {
      return;
    }

    const previousSessions = sessions;
    const duration =
      toMinutes(movingSession.hora_fin) - toMinutes(movingSession.hora_inicio);
    const targetStartMinutes = toMinutes(slot.startTime);
    const optimisticSession: ScheduleSession = {
      ...movingSession,
      sala_id: slot.roomId,
      nombre_sala: slot.roomName,
      dia_semana: slot.day,
      hora_inicio: formatTime(targetStartMinutes),
      hora_fin: formatTime(targetStartMinutes + duration),
    };

    setErrorMessage(null);
    setStatusMessage(null);
    setDraggedSessionId(null);
    setSavingSessionId(sessionId);
    setSessions((current) =>
      current.map((session) =>
        session.id === sessionId ? optimisticSession : session
      )
    );

    try {
      const savedSession = await reassignScheduleSession(sessionId, {
        sala_id: slot.roomId,
        dia_semana: slot.day,
        hora_inicio: optimisticSession.hora_inicio,
        hora_fin: optimisticSession.hora_fin,
      });
      setSessions((current) =>
        current.map((session) =>
          session.id === savedSession.id ? savedSession : session
        )
      );
      setStatusMessage('Sesión reubicada correctamente.');
    } catch (error: unknown) {
      setSessions(previousSessions);
      setErrorMessage(getScheduleApiErrorMessage(error));
    } finally {
      setSavingSessionId(null);
    }
  };

  const handlePublish = async () => {
    if (isPublished || isPublishing || sessions.length === 0) return;
    setErrorMessage(null);
    setStatusMessage(null);
    setIsPublishing(true);
    try {
      const result = await publishSchedule();
      if (!result.published || result.published_sessions !== sessions.length) {
        throw new Error('El servidor no confirmó la publicación de todas las sesiones.');
      }
      setIsPublished(true);
      setSessions((current) =>
        current.map((session) => ({ ...session, agenda_publicada: true }))
      );
      setStatusMessage('Agenda publicada correctamente.');
    } catch (error: unknown) {
      setErrorMessage(getScheduleApiErrorMessage(error));
    } finally {
      setIsPublishing(false);
    }
  };

  if (sessions.length === 0) {
    return <p className="mt-2 text-sm text-slate-600">No hay sesiones para editar.</p>;
  }

  return (
    <div className="mt-3 space-y-4" data-testid="hu17-schedule-editor">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          Arrastra una sesión a otra franja. Si el servidor rechaza el cambio,
          se restaurará la ubicación original.
        </p>
        <button
          type="button"
          onClick={() => void handlePublish()}
          disabled={isPublished || isPublishing || savingSessionId !== null}
          data-testid="hu17-publish-schedule-btn"
          className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isPublished
            ? 'Agenda publicada'
            : isPublishing
              ? 'Publicando agenda…'
              : 'Publicar agenda'}
        </button>
      </div>

      {errorMessage && (
        <p
          role="alert"
          data-testid="hu17-move-error"
          className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {errorMessage}
        </p>
      )}
      {statusMessage && (
        <p
          role="status"
          data-testid="hu17-move-status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {statusMessage}
        </p>
      )}

      <div className="space-y-5">
        {days.map((day) => {
          const slots = slotsForDay(day);
          const rooms =
            schedule.schedule_matrix.find(
              (scheduleDay) => scheduleDay.dia_semana === day
            )?.salas.map((room) => [room.sala_id, room.nombre_sala] as const) ??
            [];
          const times = [...new Set(slots.map((slot) => slot.startTime))];

          return (
            <section
              key={day}
              aria-label={`Agenda del ${day}`}
              className="overflow-x-auto rounded-xl border border-slate-200"
            >
              <h4 className="p-3 font-semibold capitalize text-slate-900">{day}</h4>
              <div className="min-w-[36rem]">
                <div
                  role="grid"
                  aria-label={`Franjas de agenda del ${day}`}
                  className="grid"
                  style={{
                    gridTemplateColumns: `6rem repeat(${rooms.length}, minmax(12rem, 1fr))`,
                  }}
                >
                  <div role="columnheader" className="border-t border-slate-200 p-2" />
                  {rooms.map(([roomId, roomName]) => (
                    <div
                      key={roomId}
                      role="columnheader"
                      className="border-l border-t border-slate-200 p-2 text-sm font-semibold"
                    >
                      {roomName}
                    </div>
                  ))}
                  {times.map((time) => (
                    <div key={time} className="contents">
                      <div
                        role="rowheader"
                        className="border-t border-slate-200 p-2 text-xs font-semibold text-slate-600"
                      >
                        {time.slice(0, 5)}
                      </div>
                      {rooms.map(([roomId]) => {
                        const slot = slots.find(
                          (candidate) =>
                            candidate.roomId === roomId &&
                            candidate.startTime === time
                        );
                        if (!slot) return <div key={`${roomId}-${time}`} />;
                        const session = slot.session;

                        return (
                          <div
                            key={`${roomId}-${time}`}
                            role="gridcell"
                            data-testid="hu17-schedule-slot"
                            data-room-id={roomId}
                            data-room-name={
                              rooms.find(([id]) => id === roomId)?.[1] ?? ''
                            }
                            data-start-time={time.slice(0, 5)}
                            onDragOver={(event) => {
                              if (!isPublished && savingSessionId === null) {
                                event.preventDefault();
                                event.dataTransfer.dropEffect = 'move';
                              }
                            }}
                            onDrop={(event) => void handleDrop(event, slot)}
                            className={`min-h-20 border-l border-t border-slate-200 p-2 ${
                              session ? 'bg-slate-50' : 'bg-white'
                            }`}
                          >
                            {session ? (
                              <article
                                draggable={!isPublished && savingSessionId === null}
                                data-testid="hu17-session-card"
                                data-session-id={session.id}
                                data-room-id={session.sala_id}
                                data-start-time={session.hora_inicio.slice(0, 5)}
                                onDragStart={(event) => {
                                  event.dataTransfer.setData(
                                    'text/plain',
                                    String(session.id)
                                  );
                                  event.dataTransfer.effectAllowed = 'move';
                                  setDraggedSessionId(session.id);
                                }}
                                onDragEnd={() => setDraggedSessionId(null)}
                                className={`rounded-lg border border-indigo-200 bg-white p-2 shadow-sm ${
                                  isPublished || savingSessionId !== null
                                    ? 'cursor-default'
                                    : 'cursor-grab active:cursor-grabbing'
                                }`}
                              >
                                <p className="text-xs font-semibold text-indigo-700">
                                  {session.hora_inicio.slice(0, 5)}–
                                  {session.hora_fin.slice(0, 5)}
                                </p>
                                <p className="mt-1 text-sm font-medium text-slate-900">
                                  {session.titulo_articulo}
                                </p>
                                <p className="mt-1 text-xs text-slate-600">
                                  {session.linea_tematica} · {session.autor_responsable}
                                </p>
                                {savingSessionId === session.id && (
                                  <span className="text-xs text-indigo-700">
                                    Guardando…
                                  </span>
                                )}
                              </article>
                            ) : (
                              <p className="flex min-h-14 items-center justify-center rounded-lg border border-dashed border-slate-200 text-xs text-slate-400">
                                Franja disponible
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
};
