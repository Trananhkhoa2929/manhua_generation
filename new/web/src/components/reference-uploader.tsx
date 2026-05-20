"use client";

import { useCallback, useRef } from "react";

interface ReferenceUploaderProps {
  referenceB64: string | null;
  setReferenceB64: (v: string | null) => void;
  disabled: boolean;
}

export function ReferenceUploader({ referenceB64, setReferenceB64, disabled }: ReferenceUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = useCallback((file: File) => {
    if (!file.type.startsWith("image/")) return;
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      // Strip data URL prefix to get raw base64
      const b64 = result.includes(",") ? result.split(",")[1] : result;
      setReferenceB64(b64);
    };
    reader.readAsDataURL(file);
  }, [setReferenceB64]);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (disabled) return;
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }, [disabled, handleFile]);

  const handlePaste = useCallback((e: React.ClipboardEvent) => {
    if (disabled) return;
    const items = e.clipboardData.items;
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile();
        if (file) handleFile(file);
        break;
      }
    }
  }, [disabled, handleFile]);

  return (
    <div className="glass rounded-2xl p-4 space-y-2">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold text-[var(--text-primary)] flex items-center gap-1.5">
          📎 Reference Image
          <span className="text-[10px] font-normal text-[var(--text-muted)]">(AI-to-AI Refinement)</span>
        </h3>
        {referenceB64 && (
          <button
            onClick={() => setReferenceB64(null)}
            disabled={disabled}
            className="text-[10px] text-[var(--accent-red)] hover:underline disabled:opacity-50"
          >
            Remove
          </button>
        )}
      </div>

      {referenceB64 ? (
        <div className="relative rounded-xl overflow-hidden border border-[var(--border-default)]">
          <img
            src={`data:image/png;base64,${referenceB64}`}
            alt="Reference"
            className="w-full h-32 object-cover"
          />
          <div className="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/60 to-transparent px-3 py-2">
            <p className="text-[10px] text-white/80">Ảnh từ GPT-5.5 hoặc nguồn khác — sẽ được trích xuất cấu trúc + uncensor</p>
          </div>
        </div>
      ) : (
        <div
          onDrop={handleDrop}
          onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
          onPaste={handlePaste}
          onClick={() => !disabled && inputRef.current?.click()}
          tabIndex={0}
          className={`rounded-xl border-2 border-dashed border-[var(--border-default)] py-6 px-4 text-center transition-all
            ${disabled ? "opacity-40 cursor-not-allowed" : "hover:border-[var(--accent-purple)]/50 hover:bg-[var(--accent-purple)]/5 cursor-pointer"}`}
        >
          <p className="text-lg mb-1">🖼️</p>
          <p className="text-xs text-[var(--text-secondary)]">
            Kéo thả, dán (Ctrl+V), hoặc click để chọn ảnh
          </p>
          <p className="text-[10px] text-[var(--text-muted)] mt-1">
            Hỗ trợ: PNG, JPG, WebP — Raw bytes từ GPT-5.5
          </p>
        </div>
      )}

      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleFile(file);
        }}
      />
    </div>
  );
}
