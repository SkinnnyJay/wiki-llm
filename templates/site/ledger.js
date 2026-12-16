import { SPAN_TAG } from "./constants.js";
import { el } from "./dom.js";

const DOT_PX = { xs: 7, s: 8, m: 9, l: 10, xl: 11, xxl: 12 };
const LEDGER_DOT_SIZES_PX = [
  DOT_PX.xxl,
  DOT_PX.s,
  DOT_PX.l,
  DOT_PX.xs,
  DOT_PX.xl,
  DOT_PX.m,
  DOT_PX.s,
  DOT_PX.l,
  DOT_PX.xs,
  DOT_PX.xxl,
];

function ledgerEntry(c, i) {
  const sz = LEDGER_DOT_SIZES_PX[i % LEDGER_DOT_SIZES_PX.length];
  const dot = el(SPAN_TAG, {
    cls: "ledger-dot",
    style: `width:${sz}px;height:${sz}px`,
  });
  const subject = String(c.subject || "");
  let tag = null;
  let title = subject;
  const m = subject.match(/^\[([^\]]+)\]\s*(.*)$/);
  if (m) {
    tag = m[1];
    title = (m[2] || "").trim() || tag;
  }
  const meta = el("div", { cls: "ledger-meta" });
  meta.appendChild(
    el("time", { cls: "ledger-date", datetime: c.date, text: c.date }),
  );
  if (tag) meta.appendChild(el(SPAN_TAG, { cls: "ledger-tag", text: tag }));
  const subj = el("p", { cls: "ledger-subject", text: title });
  subj.setAttribute("title", subject);
  const body = el("div", { cls: "ledger-body" }, [meta, subj]);
  return el("div", { cls: "ledger-entry" }, [dot, body]);
}

export function renderLedger(entries) {
  const ledgerEl = document.getElementById("app-ledger");
  if (!entries.length) {
    ledgerEl.classList.add("empty");
    return;
  }
  entries.forEach((c, i) => {
    ledgerEl.appendChild(ledgerEntry(c, i));
  });
}
