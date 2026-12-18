import { ChatApp } from "@/components/chat-app";
import { deskNonce } from "@/lib/web-auth";

export const dynamic = "force-dynamic";

export default function Home() {
  return (
    <main className="flex min-h-dvh flex-1 flex-col overflow-hidden">
      <ChatApp nonce={deskNonce()} />
    </main>
  );
}
