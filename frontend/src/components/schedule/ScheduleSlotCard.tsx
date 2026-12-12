import { Clock, UserRound } from 'lucide-react';
import type { ScheduleSession } from '../../types/schedule';
import { getSessionDurationMinutes } from './scheduleBoardUtils';

interface ScheduleSlotCardProps {
  session: ScheduleSession;
  isDragging?: boolean;
}

const thematicColors = [
  'border-indigo-200 bg-indigo-50 text-indigo-800',
  'border-violet-200 bg-violet-50 text-violet-800',
  'border-sky-200 bg-sky-50 text-sky-800',
  'border-emerald-200 bg-emerald-50 text-emerald-800',
  'border-amber-200 bg-amber-50 text-amber-800',
];

const getThematicColor = (line: string) => {
  const hash = [...line].reduce((total, character) => total + character.charCodeAt(0), 0);
  return thematicColors[hash % thematicColors.length];
};

export const ScheduleSlotCard = ({
  session,
  isDragging = false,
}: ScheduleSlotCardProps) => (
  <article
    data-testid={`hu17-slot-card-${session.id}`}
    className={`min-w-0 rounded-xl border border-slate-200 bg-white p-3 shadow-sm transition ${
      isDragging ? 'rotate-1 border-indigo-300 shadow-lg' : ''
    }`}
  >
    <h3 className="break-words text-sm font-bold leading-snug text-slate-900">
      {session.titulo_articulo}
    </h3>
    <p className="mt-2 flex min-w-0 items-start gap-1.5 break-words text-xs text-slate-600">
      <UserRound className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
      <span>{session.autor_responsable}</span>
    </p>
    <span
      className={`mt-2 inline-flex max-w-full break-words rounded-full border px-2.5 py-1 text-[11px] font-semibold ${getThematicColor(session.linea_tematica)}`}
    >
      {session.linea_tematica}
    </span>
    <p className="mt-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
      {getSessionDurationMinutes(session)} min
    </p>
  </article>
);
