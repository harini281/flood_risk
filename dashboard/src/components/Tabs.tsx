import { type ReactNode, useId, useRef, useState } from "react";

export interface Tab {
  id: string;
  label: string;
  content: ReactNode;
}

/** One panel at a time. Arrow keys move between tabs, as people using a keyboard expect. */
export function Tabs({ tabs, label }: { tabs: Tab[]; label: string }) {
  const base = useId();
  const [open, setOpen] = useState(tabs[0].id);
  const list = useRef<HTMLDivElement>(null);
  const at = Math.max(0, tabs.findIndex((t) => t.id === open));
  const go = (i: number) => {
    const next = (i + tabs.length) % tabs.length;
    setOpen(tabs[next].id);
    (list.current?.children[next] as HTMLElement | undefined)?.focus();
  };
  return (
    <div className="tabs">
      <div
        ref={list}
        className="tab-list"
        role="tablist"
        aria-label={label}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") go(at + 1);
          else if (e.key === "ArrowLeft") go(at - 1);
          else return;
          e.preventDefault();
        }}
      >
        {tabs.map((t, i) => (
          <button key={t.id} type="button" role="tab" id={`${base}-${t.id}`} aria-selected={i === at} aria-controls={`${base}-panel`} tabIndex={i === at ? 0 : -1} onClick={() => setOpen(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      <div className="tab-panel" role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${tabs[at].id}`}>
        {tabs[at].content}
      </div>
    </div>
  );
}
