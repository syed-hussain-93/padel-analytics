/**
 * Simple file-based store for MVP.
 * Each match is a JSON file in /tmp/padel-lens/<id>.json
 * Replace with Supabase when moving to production.
 */

import fs from "fs/promises";
import path from "path";

const STORE_DIR = path.join(process.cwd(), "..", "pipeline", "jobs");

export interface MatchStats {
  match_duration_seconds: number;
  match_duration_minutes: number;
  rally_count: number;
  longest_rally_seconds: number;
  active_play_seconds: number;
  active_play_percent: number;
  avg_players_detected: number;
  highlight_clips_selected: number;
  highlight_reel_duration_seconds: number;
  highlight_reel_path: string | null;
  stats_path: string;
}

export interface Match {
  id: string;
  status: "pending" | "processing" | "done" | "error";
  input_url: string;
  created_at: string;
  updated_at: string;
  stats?: MatchStats;
  error_message?: string;
}

async function ensureDir() {
  await fs.mkdir(STORE_DIR, { recursive: true });
}

function matchPath(id: string) {
  return path.join(STORE_DIR, `${id}.json`);
}

export async function createMatch(id: string, input_url: string): Promise<Match> {
  await ensureDir();
  const match: Match = {
    id,
    status: "pending",
    input_url,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  };
  await fs.writeFile(matchPath(id), JSON.stringify(match, null, 2));
  return match;
}

export async function getMatch(id: string): Promise<Match | null> {
  try {
    const raw = await fs.readFile(matchPath(id), "utf-8");
    return JSON.parse(raw) as Match;
  } catch {
    return null;
  }
}

export async function updateMatch(id: string, updates: Partial<Match>): Promise<Match | null> {
  const match = await getMatch(id);
  if (!match) return null;
  const updated = { ...match, ...updates, updated_at: new Date().toISOString() };
  await fs.writeFile(matchPath(id), JSON.stringify(updated, null, 2));
  return updated;
}
