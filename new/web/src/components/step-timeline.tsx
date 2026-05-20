"use client";

import { STEP_INFO, STEP_ORDER, type PipelineSession, type StepName } from "@/lib/api";

interface StepTimelineProps {
  session: PipelineSession;
  activeStep: StepName | null;
  isRunning: boolean;
  onStepClick: (step: StepName) => void;
}

export function StepTimeline({ session, activeStep, isRunning, onStepClick }: StepTimelineProps) {
  return (
    <div className="glass rounded-2xl p-4 animate-fade-in">
      <div className="flex items-center justify-between gap-2 overflow-x-auto">
        {STEP_ORDER.map((step, idx) => {
          const info = STEP_INFO[step];
          const result = session.steps[step];
          const isActive = activeStep === step;
          const isCompleted = result?.status === "completed";
          const isSkipped = result?.status === "skipped";
          const isFailed = result?.status === "failed";
          const isCurrentlyRunning = isActive && isRunning;
          const isEnabled = session.steps_enabled[step];

          return (
            <div key={step} className="flex items-center flex-1 min-w-0">
              {/* Step node */}
              <button
                onClick={() => isEnabled && onStepClick(step)}
                disabled={!isEnabled}
                className={`flex items-center gap-2.5 rounded-xl px-3 py-2.5 transition-all min-w-0 flex-1
                  ${isActive
                    ? "bg-[var(--accent-purple)]/15 border border-[var(--accent-purple)]/50 shadow-lg shadow-[var(--accent-purple-glow)]"
                    : isCompleted
                    ? "bg-[var(--accent-green)]/10 border border-[var(--accent-green)]/30"
                    : isFailed
                    ? "bg-[var(--accent-red)]/10 border border-[var(--accent-red)]/30"
                    : isSkipped
                    ? "bg-[var(--bg-input)] border border-[var(--border-default)] opacity-40"
                    : "bg-[var(--bg-input)] border border-[var(--border-default)] hover:border-[var(--accent-purple)]/30"
                  }
                  ${!isEnabled ? "opacity-30 cursor-not-allowed" : "cursor-pointer"}
                `}
              >
                {/* Status icon */}
                <div className={`w-8 h-8 rounded-lg flex items-center justify-center text-sm flex-shrink-0
                  ${isCurrentlyRunning
                    ? "bg-[var(--accent-purple)] text-white animate-pulse-glow"
                    : isCompleted
                    ? "bg-[var(--accent-green)] text-white"
                    : isFailed
                    ? "bg-[var(--accent-red)] text-white"
                    : isSkipped
                    ? "bg-[var(--bg-card)] text-[var(--text-muted)]"
                    : "bg-[var(--bg-card)] text-[var(--text-secondary)]"
                  }
                `}>
                  {isCurrentlyRunning ? (
                    <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none"/>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"/>
                    </svg>
                  ) : isCompleted ? "✓" : isFailed ? "✗" : isSkipped ? "—" : info.icon}
                </div>

                {/* Step info */}
                <div className="min-w-0">
                  <p className={`text-xs font-semibold truncate ${isActive ? "text-[var(--accent-purple)]" : "text-[var(--text-primary)]"}`}>
                    {info.label}
                  </p>
                  <p className="text-[10px] text-[var(--text-muted)] truncate font-mono">
                    {info.model}
                    {result?.duration_ms ? ` · ${(result.duration_ms / 1000).toFixed(1)}s` : ""}
                  </p>
                </div>
              </button>

              {/* Connector arrow */}
              {idx < STEP_ORDER.length - 1 && (
                <div className={`mx-1 flex-shrink-0 text-sm ${isCompleted ? "text-[var(--accent-green)]" : "text-[var(--border-default)]"}`}>
                  →
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
