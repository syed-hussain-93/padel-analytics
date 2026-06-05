import { notFound } from "next/navigation";
import { getMatch } from "@/lib/store";
import ShareButtons from "@/components/ShareButtons";

interface Props {
  params: Promise<{ id: string }>;
}

function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="bg-[var(--muted)] border border-[var(--border)] rounded-xl p-4 text-center">
      <div className="text-2xl font-bold text-[var(--accent)]">{value}</div>
      <div className="text-xs font-medium text-zinc-300 mt-1">{label}</div>
      {sub && <div className="text-xs text-zinc-600 mt-0.5">{sub}</div>}
    </div>
  );
}

export default async function MatchPage({ params }: Props) {
  const { id } = await params;
  const match = await getMatch(id);

  if (!match || match.status !== "done") notFound();

  const stats = match.stats!;
  const mins = Math.floor(stats.match_duration_seconds / 60);
  const secs = stats.match_duration_seconds % 60;

  return (
    <main className="min-h-screen px-4 py-12">
      <div className="max-w-2xl mx-auto space-y-8">

        {/* Header */}
        <div className="flex items-center gap-2">
          <span className="text-2xl">🎾</span>
          <h1 className="text-2xl font-bold">Padel Lens</h1>
        </div>

        {/* Highlight reel */}
        <div className="space-y-2">
          <h2 className="text-sm font-medium text-zinc-400 uppercase tracking-wider">
            Highlight Reel
          </h2>
          <div className="rounded-2xl overflow-hidden bg-black aspect-video">
            <video
              src={`/api/video/${id}`}
              controls
              autoPlay
              muted
              playsInline
              className="w-full h-full object-contain"
            />
          </div>
        </div>

        {/* Stats */}
        <div className="space-y-2">
          <h2 className="text-sm font-medium text-zinc-400 uppercase tracking-wider">
            Match Stats
          </h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <StatCard
              label="Match length"
              value={`${mins}:${secs.toString().padStart(2, "0")}`}
            />
            <StatCard
              label="Rallies"
              value={stats.rally_count.toString()}
            />
            <StatCard
              label="Longest rally"
              value={`${stats.longest_rally_seconds}s`}
            />
            <StatCard
              label="Active play"
              value={`${stats.active_play_percent}%`}
              sub="of total match"
            />
          </div>
        </div>

        {/* Share */}
        <div className="space-y-2">
          <h2 className="text-sm font-medium text-zinc-400 uppercase tracking-wider">
            Share
          </h2>
          <ShareButtons matchId={id} />
        </div>

      </div>
    </main>
  );
}
