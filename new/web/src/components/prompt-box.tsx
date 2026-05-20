"use client";

interface PromptBoxProps {
  prompt: string;
  setPrompt: (v: string) => void;
  negativePrompt: string;
  setNegativePrompt: (v: string) => void;
  aspectRatio: string;
  setAspectRatio: (v: any) => void;
  seed: number;
  setSeed: (v: number) => void;
  enableEnhance: boolean;
  setEnableEnhance: (v: boolean) => void;
  enableGenerate: boolean;
  setEnableGenerate: (v: boolean) => void;
  enableRefine: boolean;
  setEnableRefine: (v: boolean) => void;
  onStart: () => void;
  isRunning: boolean;
  hasSession: boolean;
}

const ASPECTS = [
  { value: "1:1", label: "1:1" },
  { value: "3:4", label: "3:4" },
  { value: "4:3", label: "4:3" },
  { value: "9:16", label: "9:16" },
  { value: "16:9", label: "16:9" },
];

const STEPS_TOGGLE = [
  { key: "enhance", label: "🧠 Enhance", description: "Qwen rewrites prompt" },
  { key: "generate", label: "👤 Generate", description: "Z-Image Turbo first pass" },
  { key: "refine", label: "💎 Refine", description: "Z-Image final detail pass" },
] as const;

export function PromptBox({
  prompt,
  setPrompt,
  negativePrompt,
  setNegativePrompt,
  aspectRatio,
  setAspectRatio,
  seed,
  setSeed,
  enableEnhance,
  setEnableEnhance,
  enableGenerate,
  setEnableGenerate,
  enableRefine,
  setEnableRefine,
  onStart,
  isRunning,
  hasSession,
}: PromptBoxProps) {
  const toggles: Record<string, { value: boolean; set: (v: boolean) => void }> = {
    enhance: { value: enableEnhance, set: setEnableEnhance },
    generate: { value: enableGenerate, set: setEnableGenerate },
    refine: { value: enableRefine, set: setEnableRefine },
  };

  return (
    <div className="glass rounded-2xl p-5 space-y-4">
      <div>
        <h2 className="text-sm font-bold text-[var(--text-primary)] flex items-center gap-2">
          <span className="w-5 h-5 rounded bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-cyan)] flex items-center justify-center text-[10px] text-white">✦</span>
          Creative Prompt
        </h2>
        <p className="text-xs text-[var(--text-muted)] mt-1">
          Mo ta y tuong cua ban. He thong se toi uu prompt cho Qwen, Z-Image Turbo va Z-Image.
        </p>
      </div>

      <textarea
        value={prompt}
        onChange={(e) => setPrompt(e.target.value)}
        placeholder="Vi du: Co gai mac ao dai trang di duoi mua o pho co Hoi An, anh den long vang hat bong tren mat duong uot..."
        disabled={hasSession}
        maxLength={4000}
        className="w-full min-h-[120px] rounded-xl bg-[var(--bg-input)] border border-[var(--border-default)] px-4 py-3 text-sm text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none resize-y transition-all focus:border-[var(--accent-purple)] focus:shadow-[0_0_0_3px_var(--accent-purple-glow)] disabled:opacity-50"
      />

      <div>
        <label className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Negative Prompt</label>
        <input
          value={negativePrompt}
          onChange={(e) => setNegativePrompt(e.target.value)}
          placeholder="blurry, low quality, distorted anatomy, plastic skin..."
          disabled={hasSession}
          className="mt-1.5 w-full rounded-xl bg-[var(--bg-input)] border border-[var(--border-default)] px-3 py-2 text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none focus:border-[var(--accent-purple)] disabled:opacity-50"
        />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Aspect Ratio</label>
          <div className="mt-1.5 flex gap-1">
            {ASPECTS.map((a) => (
              <button
                key={a.value}
                type="button"
                onClick={() => setAspectRatio(a.value)}
                disabled={hasSession}
                className={`flex-1 rounded-lg px-1 py-1.5 text-[10px] font-medium transition-all
                  ${aspectRatio === a.value
                    ? "bg-[var(--accent-purple)] text-white shadow-md shadow-[var(--accent-purple-glow)]"
                    : "bg-[var(--bg-input)] text-[var(--text-secondary)] hover:bg-[var(--bg-card-hover)] border border-[var(--border-default)]"
                  }
                  disabled:opacity-50 disabled:cursor-not-allowed
                `}
              >
                {a.label}
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Seed</label>
          <input
            type="number"
            value={seed}
            onChange={(e) => setSeed(Number(e.target.value))}
            min={-1}
            max={99999999}
            disabled={hasSession}
            className="mt-1.5 w-full rounded-xl bg-[var(--bg-input)] border border-[var(--border-default)] px-3 py-1.5 text-xs text-[var(--text-primary)] font-mono outline-none focus:border-[var(--accent-purple)] disabled:opacity-50"
          />
          <p className="text-[10px] text-[var(--text-muted)] mt-0.5">-1 = random</p>
        </div>
      </div>

      <div>
        <label className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wider">Pipeline Steps</label>
        <div className="mt-1.5 grid grid-cols-2 gap-2">
          {STEPS_TOGGLE.map((s) => {
            const toggle = toggles[s.key];
            return (
              <button
                key={s.key}
                type="button"
                onClick={() => toggle.set(!toggle.value)}
                disabled={hasSession || s.key === "generate"}
                className={`flex items-center gap-2 rounded-xl px-3 py-2 text-left transition-all border
                  ${toggle.value
                    ? "bg-[var(--accent-purple)]/10 border-[var(--accent-purple)]/30 text-[var(--text-primary)]"
                    : "bg-[var(--bg-input)] border-[var(--border-default)] text-[var(--text-muted)]"
                  }
                  ${hasSession || s.key === "generate" ? "opacity-60 cursor-not-allowed" : "hover:border-[var(--accent-purple)]/40 cursor-pointer"}
                `}
              >
                <div className={`w-4 h-4 rounded flex items-center justify-center text-[10px] flex-shrink-0
                  ${toggle.value ? "bg-[var(--accent-purple)] text-white" : "bg-[var(--bg-card)] text-transparent"}`}>
                  ✓
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium truncate">{s.label}</p>
                  <p className="text-[10px] text-[var(--text-muted)] truncate">{s.description}</p>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {!hasSession && (
        <button
          onClick={onStart}
          disabled={isRunning || !prompt.trim()}
          className="w-full py-3 rounded-xl font-semibold text-sm text-white transition-all
            bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-cyan)]
            hover:shadow-lg hover:shadow-[var(--accent-purple-glow)] hover:brightness-110
            active:scale-[0.98]
            disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:shadow-none"
        >
          {isRunning ? (
            <span className="flex items-center justify-center gap-2">
              <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              Dang xu ly...
            </span>
          ) : (
            "Start Pipeline"
          )}
        </button>
      )}
    </div>
  );
}
