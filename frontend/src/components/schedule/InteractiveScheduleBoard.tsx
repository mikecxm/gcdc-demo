import { useEffect, useMemo, useRef, useState } from 'react';
import {
  DragDropContext,
  Draggable,
  Droppable,
  type DropResult,
  type DragUpdate,
} from '@hello-pangea/dnd';
import { AlertTriangle, CalendarDays, LockKeyhole, Move, Upload } from 'lucide-react';
import Swal from 'sweetalert2';
import { useAuth } from '../../context/SessionContext';
import type {
  ScheduleSession,
} from '../../types/schedule';
import type {
  ScheduleWorkspaceSnapshot,
} from './scheduleWorkspaceStorage';
import { flattenScheduleSessions } from './scheduleWorkspaceStorage';
import {
  formatScheduleDate,
  getScheduleMoveConflict,
  getScheduleTimeSlots,
  getWeekdayDates,
  moveScheduleSession,
  type ScheduleDropTarget,
} from './scheduleBoardUtils';
import { ScheduleSlotCard } from './ScheduleSlotCard';

interface InteractiveScheduleBoardProps {
  workspace: ScheduleWorkspaceSnapshot;
  onWorkspaceChange: (workspace: ScheduleWorkspaceSnapshot) => void;
  onResetDemo: () => void;
}

interface RoomColumn {
  id: number;
  name: string;
}

const getCellId = (day: string, roomId: number, timeSlot: string) =>
  `${day}|${roomId}|${timeSlot.slice(0, 5).replace(':', '')}`;

const getDayTabId = (day: string) => `day|${day}`;

const parseCellId = (value: string): ScheduleDropTarget | null => {
  const [day, rawRoomId, rawTime] = value.split('|');
  const roomId = Number(rawRoomId);
  if (!day || !Number.isInteger(roomId) || !/^\d{4}$/.test(rawTime ?? '')) {
    return null;
  }

  return {
    day,
    roomId,
    startTime: `${rawTime.slice(0, 2)}:${rawTime.slice(2)}:00`,
  };
};

const parseDropTarget = (
  value: string | null,
  movingSession: ScheduleSession | null
): ScheduleDropTarget | null => {
  if (!value) return null;
  const cellTarget = parseCellId(value);
  if (cellTarget) return cellTarget;

  if (movingSession && value.startsWith('day|')) {
    const day = value.slice(4);
    if (/^\d{4}-\d{2}-\d{2}$/.test(day)) {
      return {
        day,
        roomId: movingSession.sala_id,
        startTime: movingSession.hora_inicio,
      };
    }
  }
  return null;
};

const showMoveToast = () => {
  const toast = Swal.mixin({
    toast: true,
    position: 'top-end',
    showConfirmButton: false,
    timer: 3500,
    timerProgressBar: true,
  });
  void toast.fire({
    icon: 'success',
    title: 'Movimiento aplicado en el tablero.',
    didOpen: (element) => element.setAttribute('data-testid', 'hu17-move-success-toast'),
  });
};

export const InteractiveScheduleBoard = ({
  workspace,
  onWorkspaceChange,
  onResetDemo,
}: InteractiveScheduleBoardProps) => {
  const { session } = useAuth();
  const { schedule, configuration, sessions, source } = workspace;
  const [selectedDay, setSelectedDay] = useState(
    schedule.schedule_matrix[0]?.dia_semana ??
      configuration.fecha_inicio_evento_lunes
  );
  const [dragTargetId, setDragTargetId] = useState<string | null>(null);
  const [draggedSessionId, setDraggedSessionId] = useState<number | null>(null);
  const [moveError, setMoveError] = useState<string | null>(null);
  const [isPublishModalOpen, setIsPublishModalOpen] = useState(false);
  const confirmPublishButtonRef = useRef<HTMLButtonElement>(null);

  const generatedSessions = useMemo(
    () => flattenScheduleSessions(schedule),
    [schedule]
  );
  const days = useMemo(() => getWeekdayDates(configuration), [configuration]);
  const visibleDay = days.includes(selectedDay) ? selectedDay : days[0] ?? selectedDay;
  const timeSlots = useMemo(
    () => getScheduleTimeSlots(configuration),
    [configuration]
  );
  const rooms = useMemo(() => {
    const unique = new Map<number, string>();
    generatedSessions.forEach((item) =>
      unique.set(item.sala_id, item.nombre_sala)
    );
    sessions.forEach((item) => unique.set(item.sala_id, item.nombre_sala));
    return [...unique.entries()]
      .map(([id, name]) => ({ id, name }))
      .sort((left, right) => left.name.localeCompare(right.name, 'es'));
  }, [generatedSessions, sessions]);
  const published =
    workspace.published || sessions.some((item) => item.agenda_publicada);
  const canManage = Boolean(
    session?.activeRole &&
      ['COMITE', 'ADMIN'].includes(session.activeRole)
  );
  const canEdit = canManage && !published;
  const isDemo = source === 'demo';

  useEffect(() => {
    if (!isPublishModalOpen) return;
    confirmPublishButtonRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setIsPublishModalOpen(false);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [isPublishModalOpen]);

  const getSessionAt = (day: string, room: RoomColumn, time: string) =>
    sessions.find(
      (item) =>
        item.dia_semana === day &&
        item.sala_id === room.id &&
        item.hora_inicio.slice(0, 5) === time.slice(0, 5)
    );

  const activeDragSession =
    draggedSessionId === null
      ? null
      : sessions.find((item) => item.id === draggedSessionId) ?? null;
  const activeTarget = parseDropTarget(dragTargetId, activeDragSession ?? null);
  const collisionMessage =
    activeDragSession && activeTarget
      ? getScheduleMoveConflict(activeDragSession, activeTarget, sessions)
      : null;

  const handleDragUpdate = (update: DragUpdate) => {
    setDraggedSessionId(Number(update.draggableId));
    setDragTargetId(update.destination?.droppableId ?? null);
  };

  const handleDragEnd = (result: DropResult) => {
    setDragTargetId(null);
    setDraggedSessionId(null);
    if (!result.destination || result.destination.droppableId === result.source.droppableId) {
      return;
    }

    const movingId = Number(result.draggableId);
    const movingSession = sessions.find((item) => item.id === movingId);
    const target = parseDropTarget(result.destination.droppableId, movingSession ?? null);
    if (!movingSession || !target) return;

    const conflict = getScheduleMoveConflict(movingSession, target, sessions);
    if (conflict) {
      setMoveError(conflict);
      return;
    }

    setMoveError(null);
    onWorkspaceChange({
      ...workspace,
      sessions: sessions.map((item) =>
        item.id === movingId ? moveScheduleSession(item, target) : item
      ),
    });
    setSelectedDay(target.day);
    showMoveToast();
  };

  const publishUnavailable = () => {
    void Swal.fire({
      icon: 'info',
      title: 'Publicación no disponible',
      text: 'El backend actual todavía no ofrece un endpoint para publicar la agenda oficial.',
      confirmButtonColor: '#4f46e5',
    });
  };

  const confirmPublish = () => {
    onWorkspaceChange({
      ...workspace,
      published: true,
      sessions: sessions.map((item) => ({ ...item, agenda_publicada: true })),
    });
    setIsPublishModalOpen(false);
    const toast = Swal.mixin({
      toast: true,
      position: 'top-end',
      showConfirmButton: false,
      timer: 3500,
      timerProgressBar: true,
    });
    void toast.fire({
      icon: 'success',
      title: 'Agenda demo marcada como publicada.',
      didOpen: (element) =>
        element.setAttribute('data-testid', 'hu17-publish-success-toast'),
    });
  };

  return (
    <section
      className="min-w-0 space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6"
      data-testid="hu17-schedule-board"
      aria-labelledby="hu17-schedule-board-title"
    >
      <header className="flex min-w-0 flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
            CONFERENCIA SYMPOSIA 2026 · AGENDA
          </p>
          <h2
            id="hu17-schedule-board-title"
            className="mt-1 text-xl font-bold text-slate-900"
          >
            Tablero interactivo
          </h2>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-600">
            Reubica ponencias en la agenda. Los cambios demo se guardan en
            sessionStorage y no se envían al servidor.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {isDemo && (
            <span
              data-testid="hu17-demo-mode-badge"
              className="inline-flex items-center rounded-full border border-violet-200 bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-800"
            >
              MODO DEMO
            </span>
          )}
          <span
            data-testid="hu17-schedule-status-badge"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-bold ${
              published
                ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                : 'border-amber-200 bg-amber-50 text-amber-800'
            }`}
          >
            {published ? 'PUBLICADA' : 'BORRADOR'}
          </span>
          {canManage && (
            <button
              type="button"
              onClick={() =>
                isDemo && !published
                  ? setIsPublishModalOpen(true)
                  : publishUnavailable()
              }
              disabled={published}
              data-testid="hu17-publish-schedule-btn"
              aria-describedby="hu17-publish-unavailable-alert"
              title={
                published
                  ? 'La agenda ya está publicada'
                  : isDemo
                    ? 'Publicar la agenda demo'
                    : 'Disponible en modo demo'
              }
              className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white ${
                isDemo && !published
                  ? 'bg-indigo-600 hover:bg-indigo-700'
                  : 'cursor-not-allowed bg-indigo-300'
              }`}
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              {published ? 'Agenda publicada' : 'Publicar Agenda Oficial'}
            </button>
          )}
          {isDemo && canManage && (
            <button
              type="button"
              onClick={onResetDemo}
              data-testid="hu17-reset-demo-btn"
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50"
            >
              Reiniciar demo
            </button>
          )}
        </div>
      </header>

      <div
        id="hu17-publish-unavailable-alert"
        data-testid="hu17-publish-unavailable-alert"
        role="note"
        className="flex min-w-0 items-start gap-2 rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900"
      >
        <LockKeyhole className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>
          {isDemo
            ? 'La agenda y sus movimientos se conservan en sessionStorage de esta pestaña. La publicación demo solo simula el estado y no modifica datos del servidor.'
            : 'Los movimientos se guardan en sessionStorage de esta pestaña. El backend aún no tiene endpoints para consultar un borrador, mover sesiones o publicar oficialmente.'}
        </span>
      </div>

      {moveError && (
        <p
          data-testid="hu17-move-error-alert"
          role="alert"
          className="flex min-w-0 items-start gap-2 break-words rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          {moveError}
        </p>
      )}

      <DragDropContext onDragUpdate={handleDragUpdate} onDragEnd={handleDragEnd}>
        <div
          className="flex min-w-0 gap-2 overflow-x-auto pb-2"
          role="tablist"
          aria-label="Días de la agenda"
        >
          {days.map((day) => {
            const targetId = getDayTabId(day);
            const hasCollision =
              dragTargetId === targetId && collisionMessage !== null;
            return (
              <Droppable
                key={day}
                droppableId={targetId}
                isDropDisabled={!canEdit}
              >
                {(provided, snapshot) => (
                  <button
                    ref={provided.innerRef}
                    {...provided.droppableProps}
                    id={`hu17-day-tab-${day}`}
                    type="button"
                    role="tab"
                    aria-selected={visibleDay === day}
                    onClick={() => setSelectedDay(day)}
                    data-testid={`hu17-day-tab-${day}`}
                    className={`inline-flex shrink-0 items-center gap-2 rounded-xl border px-3 py-2 text-sm font-semibold capitalize transition ${
                      hasCollision
                        ? 'border-red-500 bg-red-50 text-red-800'
                        : visibleDay === day
                          ? 'border-indigo-300 bg-indigo-50 text-indigo-800'
                          : snapshot.isDraggingOver
                            ? 'border-indigo-300 bg-indigo-50'
                            : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    <CalendarDays className="h-4 w-4" aria-hidden="true" />
                    {formatScheduleDate(day)}
                    {provided.placeholder}
                  </button>
                )}
              </Droppable>
            );
          })}
        </div>

        {dragTargetId?.startsWith('day|') && collisionMessage && (
          <p
            data-testid="hu17-collision-warning"
            role="status"
            className="rounded-lg border border-red-300 bg-red-50 p-2 text-sm font-semibold text-red-800"
          >
            {collisionMessage}
          </p>
        )}

        {rooms.length === 0 || timeSlots.length === 0 ? (
          <p
            data-testid="hu17-schedule-empty"
            role="status"
            className="rounded-xl border border-slate-200 bg-slate-50 p-5 text-sm text-slate-600"
          >
            La generación no devolvió sesiones para mostrar en el tablero.
          </p>
        ) : (
          <div
            className="min-w-0 overflow-x-auto rounded-xl border border-slate-200"
            data-testid="hu17-room-scroll-container"
          >
            <div
              className="grid min-w-max"
              style={{
                gridTemplateColumns: `minmax(6rem, 6rem) repeat(${rooms.length}, minmax(250px, 1fr))`,
                gridTemplateRows: `3.5rem repeat(${timeSlots.length}, minmax(8rem, auto))`,
              }}
            >
              <div className="sticky left-0 z-20 flex items-center justify-center border-b border-r border-slate-200 bg-slate-50 px-2 text-center text-[11px] font-bold uppercase tracking-wide text-slate-500">
                Hora
              </div>
              {rooms.map((room, roomIndex) => (
                <h3
                  key={room.id}
                  data-testid={`hu17-room-column-${room.id}`}
                  role="columnheader"
                  aria-label={`Sala ${room.name}`}
                  className="flex items-center justify-center border-b border-r border-slate-200 bg-slate-50 px-3 text-center text-sm font-bold text-slate-800"
                  style={{ gridColumn: roomIndex + 2, gridRow: 1 }}
                >
                  {room.name}
                </h3>
              ))}
              {timeSlots.map((time, rowIndex) => (
                <div
                  key={time}
                  className="sticky left-0 z-10 flex items-start justify-center border-b border-r border-slate-200 bg-slate-50 px-2 py-3 text-xs font-bold text-slate-600"
                  style={{ gridColumn: 1, gridRow: rowIndex + 2 }}
                >
                  {time.slice(0, 5)}
                </div>
              ))}
              {timeSlots.flatMap((time, rowIndex) =>
                rooms.map((room, roomIndex) => {
                  const cellId = getCellId(visibleDay, room.id, time);
                  const item = getSessionAt(visibleDay, room, time);
                  const isCollisionTarget =
                    dragTargetId === cellId && collisionMessage !== null;

                  return (
                    <Droppable
                      key={cellId}
                      droppableId={cellId}
                      isDropDisabled={!canEdit}
                    >
                      {(provided, snapshot) => (
                        <div
                          ref={provided.innerRef}
                          {...provided.droppableProps}
                          data-testid={`hu17-cell-${visibleDay}-${room.id}-${time.slice(0, 5).replace(':', '')}`}
                          className={`relative min-h-32 border-b border-r border-slate-200 p-2 transition-colors ${
                            isCollisionTarget
                              ? 'border-2 border-red-500 bg-red-50'
                              : snapshot.isDraggingOver
                                ? 'bg-indigo-50'
                                : 'bg-white'
                          }`}
                          style={{
                            gridColumn: roomIndex + 2,
                            gridRow: rowIndex + 2,
                          }}
                          aria-label={`${room.name}, ${time.slice(0, 5)}`}
                        >
                          {isCollisionTarget && (
                            <span
                              data-testid="hu17-collision-warning"
                              role="status"
                              className="mb-2 block rounded-lg bg-red-100 p-2 text-[11px] font-semibold text-red-800"
                            >
                              {collisionMessage}
                            </span>
                          )}
                          {item ? (
                            <Draggable
                              draggableId={String(item.id)}
                              index={0}
                              isDragDisabled={!canEdit}
                            >
                              {(dragProvided, dragSnapshot) => (
                                <div
                                  ref={dragProvided.innerRef}
                                  {...dragProvided.draggableProps}
                                  {...dragProvided.dragHandleProps}
                                  aria-roledescription={
                                    canEdit
                                      ? 'Tarjeta arrastrable; usa espacio para iniciar y mover'
                                      : undefined
                                  }
                                >
                                  <ScheduleSlotCard
                                    session={item}
                                    isDragging={dragSnapshot.isDragging}
                                  />
                                </div>
                              )}
                            </Draggable>
                          ) : (
                            <div
                              className="flex min-h-24 items-center justify-center rounded-lg border border-dashed border-slate-200 text-[11px] text-slate-400"
                              aria-hidden="true"
                            >
                              <Move className="mr-1 h-3.5 w-3.5" />
                              {canEdit ? 'Suelta aquí' : 'Sin ponencia'}
                            </div>
                          )}
                          {provided.placeholder}
                        </div>
                      )}
                    </Droppable>
                  );
                })
              )}
            </div>
          </div>
        )}
      </DragDropContext>

      {isPublishModalOpen && (
        <div className="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/50 p-4">
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="hu17-publish-confirm-title"
            data-testid="hu17-publish-confirm-modal"
            className="w-full max-w-lg rounded-2xl bg-white p-5 shadow-2xl sm:p-6"
          >
            <h2
              id="hu17-publish-confirm-title"
              className="text-lg font-bold text-slate-900"
            >
              Publicar agenda demo
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              La agenda quedará marcada como PUBLICADA y bloqueada para
              movimientos. Esta simulación solo se conserva en sessionStorage
              de esta pestaña; no publica información en el servidor.
            </p>
            <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={() => setIsPublishModalOpen(false)}
                data-testid="hu17-cancel-publish-btn"
                className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancelar
              </button>
              <button
                ref={confirmPublishButtonRef}
                type="button"
                onClick={confirmPublish}
                data-testid="hu17-confirm-publish-btn"
                className="rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Confirmar publicación
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
};
