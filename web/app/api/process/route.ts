import { NextRequest, NextResponse } from "next/server";
import { v4 as uuidv4 } from "uuid";
import { createMatch, updateMatch } from "@/lib/store";
import { runPipeline } from "@/lib/pipeline";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const { url } = body;

  if (!url || typeof url !== "string") {
    return NextResponse.json({ error: "Missing video URL" }, { status: 400 });
  }

  const id = uuidv4();
  await createMatch(id, url);

  // Kick off processing in the background (fire and forget)
  // For MVP this is fine — replace with Inngest for production
  (async () => {
    try {
      await updateMatch(id, { status: "processing" });
      const result = await runPipeline(url, id);
      await updateMatch(id, {
        status: "done",
        stats: result.stats as never,
      });
    } catch (err) {
      await updateMatch(id, {
        status: "error",
        error_message: err instanceof Error ? err.message : String(err),
      });
    }
  })();

  return NextResponse.json({ id });
}
