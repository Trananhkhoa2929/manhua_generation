"use client";

import { STEP_INFO, STEP_ORDER, type PipelineSession, type StepName, type StepResult } from "@/lib/api";

interface StepViewerProps {
  result: StepResult | null;
  activeStep: StepName | null;
  isRunning: boolean;
  isComplete: boolean;
  latestImage: string | null;
  session: PipelineSession | null;
  onStepSelect: (step: StepName) => void;
}

export function StepViewer({ result, activeStep, isRunning, isComplete, latestImage, session, onStepSelect }: StepViewerProps) {
  const stepInfo = activeStep ? STEP_INFO[activeStep] : null;
  const displayImage = result?.image_b64 || (isComplete ? latestImage : null);

  const stepImages: { step: StepName; image: string | null; status: string }[] = [];
  if (session) {
    for (const step of STEP_ORDER) {
      if (step === "enhance") continue;
      const r = session.steps[step];
      stepImages.push({
        step,
        image: r?.image_b64 || null,
        status: r?.status || "pending",
      });
    }
  }

  const loadingText =
    activeStep === "enhance"
      ? "Qwen dang phan tich prompt..."
      : activeStep === "generate"
      ? "Z-Image Turbo dang xu ly luot anh dau tien..."
      : "Z-Image dang hoan thien texture, da va anh sang...";

  return (
    <div className="glass rounded-2xl overflow-hidden">
      {stepInfo && (
        <div className="px-5 py-3 border-b border-[var(--border-default)] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="text-lg">{stepInfo.icon}</span>
            <div>
              <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                {isComplete ? "Pipeline Complete" : stepInfo.label}
              </h3>
              <p className="text-xs text-[var(--text-muted)]">{stepInfo.description}</p>
            </div>
          </div>
          {result?.duration_ms && (
            <span className="text-xs font-mono text-[var(--accent-green)] bg-[var(--accent-green)]/10 px-2 py-1 rounded-lg">
              {(result.duration_ms / 1000).toFixed(1)}s
            </span>
          )}
        </div>
      )}

      <div className="relative aspect-square max-h-[600px] bg-[var(--bg-primary)] flex items-center justify-center overflow-hidden">
        {isRunning ? (
          <div className="flex flex-col items-center gap-4 animate-fade-in">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-cyan)] animate-pulse-glow flex items-center justify-center">
              <svg className="animate-spin h-8 w-8 text-white" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" fill="none" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
            </div>
            <div className="text-center">
              <p className="text-sm font-semibold text-[var(--text-primary)]">{loadingText}</p>
              <p className="text-xs text-[var(--text-muted)] mt-1">Dang gui den RunPod GPU...</p>
            </div>
            <div className="w-48 h-1.5 bg-[var(--bg-card)] rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[var(--accent-purple)] to-[var(--accent-cyan)] rounded-full"
                style={{ animation: "shimmer 2s ease-in-out infinite", width: "60%" }}
              />
            </div>
          </div>
        ) : displayImage ? (
          <div className="w-full h-full animate-fade-in">
            <img
              src={`data:image/png;base64,${displayImage}`}
              alt={`Result from ${activeStep || "pipeline"}`}
              className="w-full h-full object-contain"
            />
          </div>
        ) : result?.status === "failed" ? (
          <div className="flex flex-col items-center gap-3 text-center px-6 animate-fade-in">
            <div className="w-14 h-14 rounded-2xl bg-[var(--accent-red)]/15 flex items-center justify-center text-2xl">
              X
            </div>
            <p className="text-sm font-semibold text-[var(--accent-red)]">Step Failed</p>
            <p className="text-xs text-[var(--text-secondary)] max-w-sm">{result.error}</p>
          </div>
        ) : activeStep === "enhance" && result?.status === "completed" ? (
          <div className="flex flex-col items-center gap-3 text-center px-6 animate-fade-in">
            <div className="w-14 h-14 rounded-2xl bg-[var(--accent-green)]/15 flex items-center justify-center text-2xl">
              🧠
            </div>
            <p className="text-sm font-semibold text-[var(--accent-green)]">Prompts Enhanced</p>
            <p className="text-xs text-[var(--text-secondary)]">
              Qwen da toi uu prompt cho Z-Image Turbo va Z-Image. Xem chi tiet o panel ben trai.
            </p>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3 text-center animate-fade-in">
            <div className="w-14 h-14 rounded-2xl bg-[var(--bg-card)] flex items-center justify-center text-2xl">
              🖼
            </div>
            <p className="text-sm text-[var(--text-muted)]">Ket qua se hien thi o day</p>
          </div>
        )}
      </div>

      {stepImages.some((s) => s.image) && (
        <div className="px-4 py-3 border-t border-[var(--border-default)] bg-[var(--bg-secondary)]">
          <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider mb-2">Step Comparison</p>
          <div className="flex gap-2">
            {stepImages.map(({ step, image, status }) => {
              const isSelected = activeStep === step;
              return (
                <button
                  key={step}
                  onClick={() => image && onStepSelect(step)}
                  className={`relative w-20 h-20 rounded-lg overflow-hidden border-2 transition-all flex-shrink-0
                    ${isSelected
                      ? "border-[var(--accent-purple)] shadow-lg shadow-[var(--accent-purple-glow)]"
                      : image
                      ? "border-[var(--border-default)] hover:border-[var(--accent-purple)]/50 cursor-pointer"
                      : "border-[var(--border-default)] opacity-40 cursor-default"
                    }`}
                >
                  {image ? (
                    <img
                      src={`data:image/png;base64,${image}`}
                      alt={STEP_INFO[step].label}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <div className="w-full h-full bg-[var(--bg-card)] flex items-center justify-center text-sm">
                      {STEP_INFO[step].icon}
                    </div>
                  )}
                  <div className="absolute bottom-0 left-0 right-0 bg-black/60 px-1 py-0.5">
                    <p className="text-[8px] text-white/80 text-center truncate">{STEP_INFO[step].label}</p>
                  </div>
                  {status === "completed" && (
                    <div className="absolute top-0.5 right-0.5 w-3.5 h-3.5 rounded-full bg-[var(--accent-green)] flex items-center justify-center text-[7px] text-white">
                      ✓
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
