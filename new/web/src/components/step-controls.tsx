"use client";

import { STEP_INFO, type PipelineSession, type StepName, type StepResult } from "@/lib/api";

interface StepControlsProps {
  activeStep: StepName;
  result: StepResult | null;
  isRunning: boolean;
  comment: string;
  setComment: (v: string) => void;
  promptOverride: string;
  setPromptOverride: (v: string) => void;
  onRetry: () => void;
  onNext: () => void;
  session: PipelineSession;
}

export function StepControls({
  activeStep,
  result,
  isRunning,
  comment,
  setComment,
  promptOverride,
  setPromptOverride,
  onRetry,
  onNext,
  session,
}: StepControlsProps) {
  const isCompleted = result?.status === "completed";
  const isFailed = result?.status === "failed";
  const info = STEP_INFO[activeStep];

  const stepOrder: StepName[] = ["enhance", "generate", "refine"];
  const currentIdx = stepOrder.indexOf(activeStep);
  const hasNextStep = stepOrder.slice(currentIdx + 1).some((s) => session.steps_enabled[s]);

  return (
    <div className="glass rounded-2xl p-4 space-y-3 animate-fade-in">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-sm">{info.icon}</span>
          <span className="text-xs font-semibold text-[var(--text-primary)]">{info.label}</span>
          {result?.status && (
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-medium
                ${isCompleted ? "bg-[var(--accent-green)]/15 text-[var(--accent-green)]" :
                  isFailed ? "bg-[var(--accent-red)]/15 text-[var(--accent-red)]" :
                  "bg-[var(--accent-amber)]/15 text-[var(--accent-amber)]"}`}
            >
              {result.status}
            </span>
          )}
        </div>
      </div>

      {(isCompleted || isFailed) && (
        <div className="space-y-2">
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Nhan xet hoac yeu cau chinh sua... (vi du: them anh sang am hon, fix lai khuon mat)"
            className="w-full min-h-[60px] rounded-xl bg-[var(--bg-input)] border border-[var(--border-default)] px-3 py-2 text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none resize-y focus:border-[var(--accent-purple)]"
          />

          <details className="group">
            <summary className="text-[10px] text-[var(--text-muted)] cursor-pointer hover:text-[var(--accent-purple)] transition-colors">
              Override prompt cho buoc nay (nang cao)
            </summary>
            <textarea
              value={promptOverride}
              onChange={(e) => setPromptOverride(e.target.value)}
              placeholder="Ghi de prompt cho step nay..."
              className="mt-2 w-full min-h-[50px] rounded-xl bg-[var(--bg-input)] border border-[var(--border-default)] px-3 py-2 text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] outline-none resize-y focus:border-[var(--accent-purple)] font-mono"
            />
          </details>
        </div>
      )}

      <div className="flex gap-2">
        {(isCompleted || isFailed) && (
          <button
            onClick={onRetry}
            disabled={isRunning}
            className="flex-1 py-2.5 rounded-xl text-xs font-semibold transition-all border
              bg-[var(--accent-red)]/10 border-[var(--accent-red)]/30 text-[var(--accent-red)]
              hover:bg-[var(--accent-red)]/20 hover:border-[var(--accent-red)]/50
              disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isRunning ? "Dang chay..." : "Chay lai buoc nay"}
          </button>
        )}

        {isCompleted && hasNextStep && (
          <button
            onClick={onNext}
            disabled={isRunning}
            className="flex-1 py-2.5 rounded-xl text-xs font-semibold text-white transition-all
              bg-gradient-to-r from-[var(--accent-green)] to-emerald-500
              hover:shadow-lg hover:shadow-[var(--accent-green-glow)] hover:brightness-110
              active:scale-[0.98]
              disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isRunning ? "Dang chay buoc tiep..." : "OK, chay buoc tiep"}
          </button>
        )}

        {isCompleted && !hasNextStep && (
          <button
            disabled
            className="flex-1 py-2.5 rounded-xl text-xs font-semibold text-[var(--accent-green)] bg-[var(--accent-green)]/10 border border-[var(--accent-green)]/30"
          >
            Buoc cuoi cung - Pipeline hoan tat
          </button>
        )}
      </div>
    </div>
  );
}
