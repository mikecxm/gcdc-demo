import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, CalendarDays, Loader2, RotateCw } from 'lucide-react';
import {
  getPublicSchedule,
  getPublicScheduleApiErrorMessage,
} from '../../services/publicScheduleApi';
import type {
  PublicScheduleResponse,
  PublicScheduleSession,
} from '../../types/publicSchedule';
import { PaperPresentationDetailModal } from './PaperPresentationDetailModal';
import {
  filterPublicScheduleSessions,
  getPublicScheduleViewState,
} from './publicScheduleUtils';
import { SessionItemCard } from './SessionItemCard';

interface PublicScheduleCalendarProps {
  loadSchedule?: typeof getPublicSchedule;
}

const formatDayTab = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  const date = new Date(year, month - 1, day, 12);
  return {
    weekday: new Intl.DateTimeFormat('es-CO', { weekday: 'long' }).format(date),
    date: new Intl.DateTimeFormat('es-CO', {
      day: 'numeric',
      month: 'short',
    }).format(date),
  };
};

const formatFullDay = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  return new Intl.DateTimeFormat('es-CO', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  }).format(new Date(year, month - 1, day, 12));
};

export const PublicScheduleCalendar = ({
  loadSchedule = getPublicSchedule,
}: PublicScheduleCalendarProps) => {
  const [schedule, setSchedule] = useState<PublicScheduleResponse | null>(null);
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const [selectedRoomId, setSelectedRoomId] = useState<number | null>(null);
  const [selectedSession, setSelectedSession] = useState<PublicScheduleSession | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryCount, setRetryCount] = useState(0);
  const dayTabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    loadSchedule({}, controller.signal)
      .then((result) => {
        if (!active) return;
        setSchedule(result);
        setSelectedDay(result.available_days[0] ?? null);
      })
      .catch((cause: unknown) => {
        if (!active || controller.signal.aborted) return;
        setError(getPublicScheduleApiErrorMessage(cause));
      })
      .finally(() => {
        if (active && !controller.signal.aborted) setIsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [loadSchedule, retryCount]);

  const days = useMemo(
    () => [...(schedule?.available_days ?? [])].sort((a, b) => a.localeCompare(b)),
    [schedule?.available_days]
  );
  const filteredSessions = useMemo(
    () =>
      filterPublicScheduleSessions(
        schedule?.sessions ?? [],
        selectedDay,
        selectedRoomId
      ),
    [schedule?.sessions, selectedDay, selectedRoomId]
  );
  const viewState = getPublicScheduleViewState(isLoading, error, schedule);

  const selectAdjacentDay = (currentDay: string, offset: number) => {
    const currentIndex = days.indexOf(currentDay);
    if (currentIndex < 0 || days.length === 0) return;
    const nextIndex = (currentIndex + offset + days.length) % days.length;
    setSelectedDay(days[nextIndex]);
    dayTabRefs.current[nextIndex]?.focus();
  };

  const selectedRoomValue = selectedRoomId === null ? 'all' : String(selectedRoomId);

  return (
    <main className="mx-auto w-full min-w-0 max-w-6xl space-y-6 px-3 py-5 sm:px-6 sm:py-8">
      <header className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
          Conferencia Symposia
        </p>
        <h1 className="mt-1 break-words text-2xl font-bold text-slate-950 sm:text-3xl">
          Agenda pública
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600">
          Consulta las ponencias programadas por día y sala. Selecciona una presentación
          para ver sus detalles.
        </p>
      </header>

      {viewState === 'loading' && (
        <div role="status" aria-live="polite" className="flex items-center gap-3 rounded-xl bg-white p-5 text-sm text-slate-700 shadow-sm">
          <Loader2 className="h-5 w-5 animate-spin text-indigo-700" aria-hidden="true" />
          Cargando agenda pública…
        </div>
      )}

      {viewState === 'error' && error && (
        <div
          role="alert"
          className="flex min-w-0 flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 sm:flex-row sm:items-center sm:justify-between"
        >
          <span className="flex min-w-0 items-start gap-2 break-words">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            {error}
          </span>
          <button
            type="button"
            onClick={() => {
              setIsLoading(true);
              setError(null);
              setSchedule(null);
              setSelectedDay(null);
              setSelectedRoomId(null);
              setRetryCount((count) => count + 1);
            }}
            className="inline-flex shrink-0 items-center justify-center gap-2 self-start rounded-lg border border-rose-300 bg-white px-3 py-2 font-semibold text-rose-800 hover:bg-rose-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-600 sm:self-auto"
          >
            <RotateCw className="h-4 w-4" aria-hidden="true" />
            Reintentar
          </button>
        </div>
      )}

      {viewState === 'unpublished' && (
        <section
          aria-live="polite"
          className="rounded-2xl border border-amber-200 bg-amber-50 p-5 text-amber-950 sm:p-6"
        >
          <h2 className="font-semibold">La agenda aún no está publicada</h2>
          <p className="mt-1 text-sm leading-relaxed text-amber-900">
            Las sesiones estarán disponibles aquí cuando se publique la agenda oficial.
          </p>
        </section>
      )}

      {viewState === 'published-empty' && (
          <section
            aria-live="polite"
            className="rounded-2xl border border-slate-200 bg-white p-5 text-slate-800 sm:p-6"
          >
            <h2 className="font-semibold">La agenda publicada no tiene sesiones</h2>
            <p className="mt-1 text-sm leading-relaxed text-slate-600">
              No hay ponencias disponibles para consultar por el momento.
            </p>
          </section>
        )}

      {viewState === 'published-with-sessions' && schedule && (
          <section aria-label="Ponencias de la agenda publicada" className="min-w-0 space-y-5">
            <div className="flex min-w-0 flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-end sm:justify-between sm:p-5">
              <div className="min-w-0">
                <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
                  <CalendarDays className="h-5 w-5 shrink-0 text-indigo-700" aria-hidden="true" />
                  Explorar ponencias
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  {schedule.total_sessions} ponencias en la agenda oficial
                </p>
              </div>
              <div className="flex min-w-0 flex-col gap-1.5 sm:w-64">
                <label htmlFor="public-schedule-room" className="text-sm font-medium text-slate-700">
                  Filtrar por sala
                </label>
                <select
                  id="public-schedule-room"
                  value={selectedRoomValue}
                  onChange={(event) =>
                    setSelectedRoomId(
                      event.target.value === 'all' ? null : Number(event.target.value)
                    )
                  }
                  className="min-w-0 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20"
                >
                  <option value="all">Todas las salas</option>
                  {schedule.available_rooms.map((room) => (
                    <option key={room.id} value={room.id}>
                      {room.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {days.length > 0 && (
              <div
                role="tablist"
                aria-label="Días disponibles"
                className="flex min-w-0 flex-wrap gap-2"
              >
                {days.map((day, index) => {
                  const dayLabel = formatDayTab(day);
                  const isSelected = selectedDay === day;
                  return (
                    <button
                      key={day}
                      ref={(element) => {
                        dayTabRefs.current[index] = element;
                      }}
                      type="button"
                      role="tab"
                      id={`public-schedule-tab-${day}`}
                      aria-selected={isSelected}
                      aria-controls="public-schedule-day-panel"
                      tabIndex={isSelected ? 0 : -1}
                      onClick={() => setSelectedDay(day)}
                      onKeyDown={(event) => {
                        if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
                          event.preventDefault();
                          selectAdjacentDay(day, 1);
                        } else if (
                          event.key === 'ArrowLeft' ||
                          event.key === 'ArrowUp'
                        ) {
                          event.preventDefault();
                          selectAdjacentDay(day, -1);
                        } else if (event.key === 'Home') {
                          event.preventDefault();
                          setSelectedDay(days[0]);
                          dayTabRefs.current[0]?.focus();
                        } else if (event.key === 'End') {
                          event.preventDefault();
                          setSelectedDay(days[days.length - 1]);
                          dayTabRefs.current[days.length - 1]?.focus();
                        }
                      }}
                      className={`min-w-[7rem] flex-1 rounded-xl border px-3 py-2.5 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 focus-visible:ring-offset-2 sm:min-w-[8rem] sm:flex-none ${
                        isSelected
                          ? 'border-indigo-700 bg-indigo-700 text-white'
                          : 'border-slate-200 bg-white text-slate-700 hover:border-indigo-300 hover:bg-indigo-50'
                      }`}
                    >
                      <span className="block text-sm font-semibold capitalize">
                        {dayLabel.weekday}
                      </span>
                      <span className={`mt-0.5 block text-xs ${isSelected ? 'text-indigo-100' : 'text-slate-500'}`}>
                        {dayLabel.date}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            <section
              id="public-schedule-day-panel"
              role="tabpanel"
              aria-labelledby={
                selectedDay ? `public-schedule-tab-${selectedDay}` : undefined
              }
              tabIndex={0}
              className="min-w-0 space-y-4 rounded-2xl bg-slate-50 p-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 sm:p-5"
            >
              {selectedDay && (
                <h3 className="break-words text-lg font-semibold capitalize text-slate-900">
                  {formatFullDay(selectedDay)}
                </h3>
              )}
              {filteredSessions.length === 0 ? (
                <p role="status" className="rounded-xl bg-white p-4 text-sm text-slate-600">
                  No hay ponencias que coincidan con los filtros seleccionados.
                </p>
              ) : (
                <ul className="grid min-w-0 grid-cols-1 gap-3 lg:grid-cols-2">
                  {filteredSessions.map((session) => (
                    <li key={session.session_id} className="min-w-0">
                      <SessionItemCard
                        session={session}
                        onSelect={setSelectedSession}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </section>
        )}

      <PaperPresentationDetailModal
        session={selectedSession}
        onClose={() => setSelectedSession(null)}
      />
    </main>
  );
};
