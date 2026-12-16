import { Clock3, MapPin } from 'lucide-react';
import type { PublicScheduleSession } from '../../types/publicSchedule';

interface SessionItemCardProps {
  session: PublicScheduleSession;
  onSelect: (session: PublicScheduleSession) => void;
}

const formatTime = (value: string) => value.slice(0, 5);

export const SessionItemCard = ({ session, onSelect }: SessionItemCardProps) => {
  const responsibleAuthor =
    session.paper.authors.find((author) => author.role === 'responsible') ??
    session.paper.authors[0];
  const timeRange = `${formatTime(session.start_time)}–${formatTime(session.end_time)}`;

  return (
    <button
      type="button"
      onClick={() => onSelect(session)}
      aria-haspopup="dialog"
      aria-label={`Ver detalle de ${session.paper.title}, ${timeRange}, ${session.room.name}`}
      className="block w-full min-w-0 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-indigo-300 hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-600 focus-visible:ring-offset-2 sm:p-5"
    >
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2 text-sm text-slate-600">
        <span className="inline-flex items-center gap-1.5 font-semibold text-indigo-700">
          <Clock3 className="h-4 w-4 shrink-0" aria-hidden="true" />
          {timeRange}
        </span>
        <span className="inline-flex min-w-0 items-center gap-1.5">
          <MapPin className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
          <span className="break-words">{session.room.name}</span>
        </span>
      </div>
      <h3 className="mt-3 min-w-0 break-words text-base font-semibold leading-snug text-slate-900 sm:text-lg">
        {session.paper.title}
      </h3>
      <div className="mt-3 flex min-w-0 flex-wrap items-center gap-2 text-sm">
        {responsibleAuthor && (
          <span className="min-w-0 break-words text-slate-700">
            {responsibleAuthor.name}
          </span>
        )}
        <span className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">
          {session.paper.thematic_line}
        </span>
      </div>
    </button>
  );
};
