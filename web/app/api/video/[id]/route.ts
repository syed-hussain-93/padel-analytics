import { NextRequest, NextResponse } from "next/server";
import { getMatch } from "@/lib/store";
import fs from "fs";
import path from "path";

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const match = await getMatch(id);

  if (!match || match.status !== "done" || !match.stats?.highlight_reel_path) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const videoPath = match.stats.highlight_reel_path;

  if (!fs.existsSync(videoPath)) {
    return NextResponse.json({ error: "Video file missing" }, { status: 404 });
  }

  const stat = fs.statSync(videoPath);
  const stream = fs.createReadStream(videoPath);

  return new NextResponse(stream as unknown as ReadableStream, {
    headers: {
      "Content-Type": "video/mp4",
      "Content-Length": stat.size.toString(),
      "Content-Disposition": `inline; filename="highlights_${id}.mp4"`,
    },
  });
}
