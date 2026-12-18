import { issueSession } from "@/lib/web-auth";

export function POST(req: Request) {
  return issueSession(req);
}
