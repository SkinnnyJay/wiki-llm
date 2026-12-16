import type { UIMessage } from "ai";
import { TEXT_KIND, USER_ROLE } from "@/lib/constants/agent-protocol";
import { isString } from "@/lib/type-guards";

export function getTextFromUIMessage(message: UIMessage): string {
  return message.parts
    .filter(
      (p): p is { type: "text"; text: string } =>
        p.type === TEXT_KIND && isString((p as { text?: string }).text),
    )
    .map((p) => p.text)
    .join("");
}

export function lastUserText(messages: UIMessage[]): string | null {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const m = messages[i];
    if (!m) continue;
    if (m.role !== USER_ROLE) continue;
    const parts = m.parts ?? [];
    const text = parts
      .filter(
        (p): p is { type: "text"; text: string } =>
          p.type === TEXT_KIND && isString((p as { text?: string }).text),
      )
      .map((p) => p.text)
      .join("");
    if (text.trim()) return text;
  }
  return null;
}
