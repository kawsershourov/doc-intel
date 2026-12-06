"use client";

import { useId, useRef, useState, type DragEvent, type KeyboardEvent } from "react";

export const ACCEPTED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"];

interface Props {
  onFiles: (files: File[]) => void;
  maxMb?: number;
  disabled?: boolean;
}

interface Rejection {
  name: string;
  reason: string;
}

function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot).toLowerCase();
}

export function UploadDropzone({ onFiles, maxMb = 200, disabled = false }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const hintId = useId();
  const [dragging, setDragging] = useState(false);
  const [rejected, setRejected] = useState<Rejection[]>([]);

  function take(list: FileList | File[] | null | undefined) {
    const files = Array.from(list ?? []);
    if (!files.length) return;
    const ok: File[] = [];
    const bad: Rejection[] = [];
    for (const f of files) {
      if (!ACCEPTED_EXTENSIONS.includes(extensionOf(f.name))) {
        bad.push({ name: f.name, reason: "is not a supported file type" });
      } else if (f.size === 0) {
        bad.push({ name: f.name, reason: "is empty" });
      } else if (f.size > maxMb * 1024 * 1024) {
        bad.push({ name: f.name, reason: `is larger than ${maxMb} MB` });
      } else {
        ok.push(f);
      }
    }
    setRejected(bad);
    if (ok.length) onFiles(ok);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    if (!disabled) take(e.dataTransfer?.files);
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      inputRef.current?.click();
    }
  }

  return (
    <div>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-disabled={disabled}
        aria-describedby={hintId}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={onKey}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex cursor-pointer items-center gap-5 rounded-md border-2 border-dashed px-6 py-5 transition-colors ${
          dragging ? "border-carbon bg-carbon-wash" : "border-rule-strong bg-sheet hover:border-carbon"
        } ${disabled ? "cursor-not-allowed opacity-60" : ""}`}
      >
        <svg aria-hidden width="36" height="36" viewBox="0 0 36 36" className="shrink-0 text-carbon">
          <path d="M10 4h11l7 7v19a2 2 0 0 1-2 2H10a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" fill="none" stroke="currentColor" strokeWidth="1.8" />
          <path d="M21 4v7h7M18 27V16m-4.5 4.5L18 16l4.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div>
          <p className="text-lg font-semibold text-ink">
            Add files <span className="font-normal text-ink-soft">or drop them here</span>
          </p>
          <p id={hintId} className="text-sm text-ink-faint">
            PDF, JPG, PNG, TIFF, Excel or CSV. Several at once, up to {maxMb} MB each.
          </p>
        </div>
      </div>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPTED_EXTENSIONS.join(",")}
        aria-label="Choose files"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          take(e.target.files);
          e.target.value = "";
        }}
      />
      {rejected.length > 0 && (
        <div role="alert" className="mt-3 rounded-md border border-failed/30 bg-failed/5 px-4 py-3 text-sm text-failed">
          <p className="font-semibold">
            {rejected.length === 1 ? "1 file was not added:" : `${rejected.length} files were not added:`}
          </p>
          <ul className="mt-1 list-disc pl-5">
            {rejected.map((r) => (
              <li key={r.name}>
                <span className="font-medium">{r.name}</span> {r.reason}.
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
