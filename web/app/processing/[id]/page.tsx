"use client";

import { useEffect, useState } from "react";
import { useRouter, useParams } from "next/navigation";

const STEPS = [
  "Downloading video",
  "Analysing motion",
  "Identifying highlights",
  "Cutting reel",
  "Finalising",
];

export default function ProcessingPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    // Cycle through steps visually while polling
    const stepTimer = setInterval(() => {
      setStep((s) => Math.min(s + 1, STEPS.length - 1));
    }, 18000); // advance every 18s (~90s total for 5 steps)

    // Poll for completion
    const poll = setInterval(async () => {
      try {
        const res = await fetch(`/api/status/${id}`);
        if (!res.ok) throw new Error("Status check failed");
        const data = await res.json();

        if (data.status === "done") {
          clearInterval(poll);
          clearInterval(stepTimer);
          router.push(`/match/${id}`);
        } else if (data.status === "error") {
          clearInterval(poll);
          clearInterval(stepTimer);
          setError(data.message || "Processing failed");
        }
      } catch {
        // silently retry
      }
    }, 5000);

    return () => {
      clearInterval(poll);
      clearInterval(stepTimer);
    };
  }, [id, router]);

  return (
    <main className="min-h-screen flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-md text-center space-y-10">
        {/* Animated icon */}
        <div className="text-6xl animate-pulse">🎾</div>

        <div className="space-y-2">
          <h2 className="text-xl font-semibold">Processing your match</h2>
          <p className="text-zinc-500 text-sm">
            This takes 5–15 minutes depending on match length.
            <br />
            You can close this tab — the link will still work.
          </p>
        </div>

        {/* Step progress */}
        <div className="space-y-3 text-left">
          {STEPS.map((label, i) => (
            <div key={label} className="flex items-center gap-3">
              <div
                className={`w-5 h-5 rounded-full flex items-center justify-center text-xs flex-shrink-0 transition-all duration-500 ${
                  i < step
                    ? "bg-[var(--accent)] text-black"
                    : i === step
                    ? "border-2 border-[var(--accent)] animate-pulse"
                    : "border border-[var(--border)]"
                }`}
              >
                {i < step ? "✓" : ""}
              </div>
              <span
                className={`text-sm transition-colors duration-500 ${
                  i <= step ? "text-zinc-200" : "text-zinc-600"
                }`}
              >
                {label}
              </span>
            </div>
          ))}
        </div>

        {error && (
          <p className="text-sm text-red-400 bg-red-950/30 border border-red-900 rounded-lg px-3 py-2">
            {error}
          </p>
        )}
      </div>
    </main>
  );
}
