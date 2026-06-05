/**
 * Calls the Python pipeline as a child process.
 * Accepts a Google Drive URL or local file path.
 */

import { spawn } from "child_process";
import path from "path";
import fs from "fs/promises";

const PIPELINE_DIR = path.join(process.cwd(), "..", "pipeline");
const PYTHON = path.join(process.cwd(), "..", "venv", "bin", "python");
const OUTPUT_DIR = path.join(PIPELINE_DIR, "output");

/**
 * Convert a Google Drive share link to a direct download URL.
 * Handles both /file/d/<id>/view and ?id=<id> formats.
 */
export function driveToDirectUrl(shareUrl: string): string {
  const fileIdMatch =
    shareUrl.match(/\/file\/d\/([a-zA-Z0-9_-]+)/) ||
    shareUrl.match(/[?&]id=([a-zA-Z0-9_-]+)/);

  if (!fileIdMatch) return shareUrl; // not a Drive URL, pass through
  return `https://drive.google.com/uc?export=download&id=${fileIdMatch[1]}`;
}

export interface PipelineResult {
  highlight_reel_path: string | null;
  stats: Record<string, unknown>;
}

export async function runPipeline(
  inputUrl: string,
  jobId: string
): Promise<PipelineResult> {
  await fs.mkdir(OUTPUT_DIR, { recursive: true });

  const directUrl = driveToDirectUrl(inputUrl);

  return new Promise((resolve, reject) => {
    const script = path.join(PIPELINE_DIR, "run_job.py");

    const proc = spawn(PYTHON, [script, directUrl, jobId, OUTPUT_DIR], {
      cwd: PIPELINE_DIR,
      env: { ...process.env },
    });

    let stdout = "";
    let stderr = "";

    proc.stdout.on("data", (d) => { stdout += d.toString(); });
    proc.stderr.on("data", (d) => { stderr += d.toString(); });

    proc.on("close", async (code) => {
      if (code !== 0) {
        reject(new Error(`Pipeline exited ${code}: ${stderr.slice(-500)}`));
        return;
      }

      // Pipeline writes stats JSON to output dir
      const statsPath = path.join(OUTPUT_DIR, `${jobId}_stats.json`);
      try {
        const raw = await fs.readFile(statsPath, "utf-8");
        const stats = JSON.parse(raw);
        resolve({
          highlight_reel_path: stats.highlight_reel_path ?? null,
          stats,
        });
      } catch {
        reject(new Error(`Could not read stats output: ${stdout}`));
      }
    });
  });
}
