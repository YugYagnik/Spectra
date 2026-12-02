import { useId, useRef, useState, type DragEvent } from "react";

import { Icon } from "./Icon";

/**
 * Drag-and-drop area with a regular file picker (keyboard: Tab to the button).
 * It only reports the chosen file; validation belongs to the caller.
 */
export function FileDropzone({ accept, title, hint, onFile, inputLabel }: {
  accept: string;
  title: string;
  hint: string;
  inputLabel: string;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const hintId = useId();

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDrag(false);
    const file = e.dataTransfer.files?.[0];
    if (file) onFile(file);
  };

  return (
    <div
      className="dropzone"
      data-drag={drag}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={(e) => {
        // Moving over a child (icon, button, text) also fires dragleave; only clear when leaving the zone.
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrag(false);
      }}
      onDrop={onDrop}
      onClick={(e) => { if (e.target === e.currentTarget) input.current?.click(); }}
      data-testid="dropzone"
    >
      <Icon name="upload" size={30} />
      <h3>{title}</h3>
      <p className="muted" style={{ marginBottom: 16 }}>Drag and drop a file here, or</p>
      <button type="button" className="btn btn-primary" onClick={() => input.current?.click()}
              aria-describedby={hintId}>
        Choose a file
      </button>
      <p className="hint" id={hintId}>{hint}</p>
      <input
        ref={input}
        type="file"
        accept={accept}
        aria-label={inputLabel}
        className="visually-hidden"
        tabIndex={-1}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
          e.target.value = "";          // allow choosing the same file again
        }}
      />
    </div>
  );
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} kB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
