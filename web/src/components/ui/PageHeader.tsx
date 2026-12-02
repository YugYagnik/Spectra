import type { ReactNode } from "react";

export function PageHeader({ eyebrow, title, children }: { eyebrow?: string; title: string; children?: ReactNode }) {
  return (
    <header className="page-header">
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </header>
  );
}

export function Panel({ title, aside, children, labelledBy }: {
  title?: string; aside?: ReactNode; children: ReactNode; labelledBy?: string;
}) {
  return (
    <section className="panel" aria-labelledby={labelledBy}>
      {(title || aside) && (
        <div className="panel-head">
          {title && <h2 id={labelledBy} style={{ fontSize: "1.25rem" }}>{title}</h2>}
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}
