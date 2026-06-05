"use client";

import { useState } from "react";

export default function ShareButtons({ matchId }: { matchId: string }) {
  const [copied, setCopied] = useState(false);

  const shareUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/match/${matchId}`
      : "";

  const videoUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/api/video/${matchId}`
      : "";

  function copyLink() {
    navigator.clipboard.writeText(shareUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="flex flex-wrap gap-3">
      <button
        onClick={copyLink}
        className="flex items-center gap-2 bg-[var(--muted)] border border-[var(--border)] hover:border-zinc-500 text-sm px-4 py-2.5 rounded-lg transition-colors"
      >
        {copied ? "✓ Copied!" : "🔗 Copy link"}
      </button>

      <a
        href={videoUrl}
        download={`padel_highlights_${matchId}.mp4`}
        className="flex items-center gap-2 bg-[var(--muted)] border border-[var(--border)] hover:border-zinc-500 text-sm px-4 py-2.5 rounded-lg transition-colors"
      >
        ⬇️ Download MP4
      </a>

      <a
        href={`https://wa.me/?text=${encodeURIComponent(`Check out my padel highlights 🎾 ${shareUrl}`)}`}
        target="_blank"
        rel="noopener noreferrer"
        className="flex items-center gap-2 bg-[var(--muted)] border border-[var(--border)] hover:border-zinc-500 text-sm px-4 py-2.5 rounded-lg transition-colors"
      >
        💬 Share on WhatsApp
      </a>
    </div>
  );
}
