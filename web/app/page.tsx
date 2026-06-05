"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function Home() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;

    setLoading(true);
    setError("");

    try {
      const res = await fetch("/api/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim() }),
      });

      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.error || "Something went wrong");
      }

      const { id } = await res.json();
      router.push(`/processing/${id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-4">
      {/* Logo */}
      <div className="mb-12 text-center">
        <div className="flex items-center gap-2 justify-center mb-3">
          <span className="text-3xl">🎾</span>
          <h1 className="text-3xl font-bold tracking-tight">Padel Lens</h1>
        </div>
        <p className="text-zinc-400 text-lg">
          Upload your match. Get highlights and stats in minutes.
        </p>
      </div>

      {/* Upload card */}
      <div className="w-full max-w-xl bg-[var(--muted)] border border-[var(--border)] rounded-2xl p-8">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-zinc-300 mb-2">
              Google Drive video link
            </label>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://drive.google.com/file/d/..."
              className="w-full bg-[var(--background)] border border-[var(--border)] rounded-lg px-4 py-3 text-sm text-zinc-100 placeholder-zinc-600 focus:outline-none focus:border-[var(--accent)] transition-colors"
              disabled={loading}
            />
            <p className="text-xs text-zinc-500 mt-1.5">
              Make sure sharing is set to &quot;Anyone with the link&quot;
            </p>
          </div>

          {error && (
            <p className="text-sm text-red-400 bg-red-950/30 border border-red-900 rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading || !url.trim()}
            className="w-full bg-[var(--accent)] text-black font-semibold py-3 rounded-lg text-sm hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed transition-opacity"
          >
            {loading ? "Submitting…" : "Analyse match →"}
          </button>
        </form>
      </div>

      {/* What you get */}
      <div className="mt-12 grid grid-cols-3 gap-6 w-full max-w-xl text-center">
        {[
          { icon: "🎬", label: "Highlight reel", sub: "~90 seconds" },
          { icon: "📊", label: "Match stats", sub: "Rally count, active play" },
          { icon: "📤", label: "Share link", sub: "No app needed" },
        ].map(({ icon, label, sub }) => (
          <div key={label} className="space-y-1">
            <div className="text-2xl">{icon}</div>
            <div className="text-sm font-medium">{label}</div>
            <div className="text-xs text-zinc-500">{sub}</div>
          </div>
        ))}
      </div>
    </main>
  );
}
