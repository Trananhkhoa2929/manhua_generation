"use client";

import { useCallback, useRef, useState } from "react";
import {
  advancePipeline,
  createPipeline,
  getPipeline,
  runStep,
  STEP_INFO,
  STEP_ORDER,
  type CreatePipelineRequest,
  type PipelineSession,
  type StepName,
  type StepResult,
} from "@/lib/api";
import { PromptBox } from "./prompt-box";
import { ReferenceUploader } from "./reference-uploader";
import { StepControls } from "./step-controls";
import { StepTimeline } from "./step-timeline";
import { StepViewer } from "./step-viewer";

type AspectRatio = "1:1" | "3:4" | "4:3" | "9:16" | "16:9";

export function PipelineStudio() {
  const [prompt, setPrompt] = useState("");
  const [negativePrompt, setNegativePrompt] = useState("");
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>("1:1");
  const [seed, setSeed] = useState(-1);
  const [referenceB64, setReferenceB64] = useState<string | null>(null);

  const [enableEnhance, setEnableEnhance] = useState(true);
  const [enableGenerate, setEnableGenerate] = useState(true);
  const [enableRefine, setEnableRefine] = useState(true);

  const [session, setSession] = useState<PipelineSession | null>(null);
  const [activeStep, setActiveStep] = useState<StepName | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stepComment, setStepComment] = useState("");
  const [promptOverride, setPromptOverride] = useState("");

  const viewerRef = useRef<HTMLDivElement>(null);

  const scrollToViewer = () => {
    viewerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleStart = useCallback(async () => {
    if (!prompt.trim()) {
      setError("Prompt khong duoc de trong");
      return;
    }

    setError(null);
    setIsRunning(true);

    try {
      const req: CreatePipelineRequest = {
        prompt: prompt.trim(),
        negative_prompt: negativePrompt.trim(),
        aspect_ratio: aspectRatio,
        seed,
        reference_image_b64: referenceB64 || undefined,
        enable_enhance: enableEnhance,
        enable_generate: enableGenerate,
        enable_refine: enableRefine,
      };

      const { session_id, session: newSession } = await createPipeline(req);
      setSession(newSession);

      const firstStep = newSession.current_step;
      if (firstStep) {
        setActiveStep(firstStep);
        scrollToViewer();
        await runStep(session_id, firstStep);
        const updated = await getPipeline(session_id);
        setSession(updated);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to start pipeline");
    } finally {
      setIsRunning(false);
    }
  }, [prompt, negativePrompt, aspectRatio, seed, referenceB64, enableEnhance, enableGenerate, enableRefine]);

  const handleRunStep = useCallback(async (step: StepName) => {
    if (!session) return;

    setIsRunning(true);
    setError(null);
    setActiveStep(step);

    try {
      await runStep(session.session_id, step, {
        prompt_override: promptOverride.trim() || undefined,
        comment: stepComment.trim() || undefined,
      });
      const updated = await getPipeline(session.session_id);
      setSession(updated);
      setStepComment("");
      setPromptOverride("");
    } catch (e) {
      setError(e instanceof Error ? e.message : `Step ${step} failed`);
    } finally {
      setIsRunning(false);
    }
  }, [session, promptOverride, stepComment]);

  const handleNext = useCallback(async () => {
    if (!session) return;

    setIsRunning(true);
    setError(null);

    try {
      const updated = await advancePipeline(session.session_id);
      setSession(updated);

      if (updated.current_step) {
        setActiveStep(updated.current_step);
        await runStep(updated.session_id, updated.current_step);
        const refreshed = await getPipeline(updated.session_id);
        setSession(refreshed);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to advance");
    } finally {
      setIsRunning(false);
    }
  }, [session]);

  const handleReset = useCallback(() => {
    setSession(null);
    setActiveStep(null);
    setError(null);
    setStepComment("");
    setPromptOverride("");
  }, []);

  const currentResult: StepResult | null =
    session && activeStep ? session.steps[activeStep] || null : null;

  const isComplete = session && !session.current_step;

  const getLatestImage = (): string | null => {
    if (!session) return null;
    for (const step of [...STEP_ORDER].reverse()) {
      const result = session.steps[step];
      if (result?.image_b64) return result.image_b64;
    }
    return null;
  };

  return (
    <main className="min-h-screen w-full">
      <header className="sticky top-0 z-50 glass border-b border-[var(--border-default)]">
        <div className="mx-auto max-w-7xl px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-cyan)] flex items-center justify-center text-white text-sm font-bold">
              D
            </div>
            <div>
              <h1 className="text-sm font-semibold text-[var(--text-primary)]">Decoupled Pipeline</h1>
              <p className="text-xs text-[var(--text-muted)]">Interactive Generation Studio</p>
            </div>
          </div>
          {session && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-[var(--text-muted)] font-mono">
                Session: {session.session_id}
              </span>
              <button
                onClick={handleReset}
                className="px-3 py-1.5 rounded-lg text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-card)] transition-all"
              >
                New Session
              </button>
            </div>
          )}
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-4 py-6 space-y-6">
        {session && (
          <StepTimeline
            session={session}
            activeStep={activeStep}
            isRunning={isRunning}
            onStepClick={(step: StepName) => {
              setActiveStep(step);
              scrollToViewer();
            }}
          />
        )}

        <div className="grid grid-cols-1 lg:grid-cols-[1fr_1.4fr] gap-6">
          <div className="space-y-4">
            <PromptBox
              prompt={prompt}
              setPrompt={setPrompt}
              negativePrompt={negativePrompt}
              setNegativePrompt={setNegativePrompt}
              aspectRatio={aspectRatio}
              setAspectRatio={setAspectRatio}
              seed={seed}
              setSeed={setSeed}
              enableEnhance={enableEnhance}
              setEnableEnhance={setEnableEnhance}
              enableGenerate={enableGenerate}
              setEnableGenerate={setEnableGenerate}
              enableRefine={enableRefine}
              setEnableRefine={setEnableRefine}
              onStart={handleStart}
              isRunning={isRunning}
              hasSession={!!session}
            />

            <ReferenceUploader
              referenceB64={referenceB64}
              setReferenceB64={setReferenceB64}
              disabled={!!session}
            />

            {session?.steps?.enhance?.enhanced_prompts && (
              <div className="glass rounded-2xl p-4 space-y-3 animate-fade-in">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-purple)]">
                  🧠 Enhanced Prompts
                </h3>
                {Object.entries(session.steps.enhance.enhanced_prompts).map(([key, val]) => (
                  <div key={key} className="space-y-1">
                    <span className="text-xs font-mono text-[var(--accent-cyan)]">{key.toUpperCase()}</span>
                    <p className="text-xs text-[var(--text-secondary)] leading-relaxed">{val}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div ref={viewerRef} className="space-y-4">
            {session ? (
              <>
                <StepViewer
                  result={currentResult}
                  activeStep={activeStep}
                  isRunning={isRunning}
                  isComplete={!!isComplete}
                  latestImage={getLatestImage()}
                  session={session}
                  onStepSelect={(step: StepName) => setActiveStep(step)}
                />

                {activeStep && !isComplete && (
                  <StepControls
                    activeStep={activeStep}
                    result={currentResult}
                    isRunning={isRunning}
                    comment={stepComment}
                    setComment={setStepComment}
                    promptOverride={promptOverride}
                    setPromptOverride={setPromptOverride}
                    onRetry={() => handleRunStep(activeStep)}
                    onNext={handleNext}
                    session={session}
                  />
                )}

                {isComplete && (
                  <div className="glass rounded-2xl p-6 text-center animate-slide-up">
                    <div className="text-4xl mb-3">🎉</div>
                    <h3 className="text-lg font-semibold text-[var(--text-primary)]">Pipeline Complete!</h3>
                    <p className="text-sm text-[var(--text-secondary)] mt-1">
                      All steps finished. Your final image is ready.
                    </p>
                    <div className="mt-4 flex gap-3 justify-center">
                      <button
                        onClick={() => {
                          const img = getLatestImage();
                          if (img) {
                            const link = document.createElement("a");
                            link.href = `data:image/png;base64,${img}`;
                            link.download = `pipeline-${session.session_id}.png`;
                            link.click();
                          }
                        }}
                        className="px-5 py-2.5 rounded-xl bg-[var(--accent-green)] text-white text-sm font-semibold hover:brightness-110 transition-all"
                      >
                        Download Final Image
                      </button>
                      <button
                        onClick={handleReset}
                        className="px-5 py-2.5 rounded-xl bg-[var(--bg-card)] text-[var(--text-secondary)] text-sm font-medium hover:bg-[var(--bg-card-hover)] transition-all border border-[var(--border-default)]"
                      >
                        Start New
                      </button>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="glass rounded-2xl p-8 flex flex-col items-center justify-center min-h-[500px] text-center">
                <div className="w-20 h-20 rounded-2xl bg-gradient-to-br from-[var(--accent-purple)] to-[var(--accent-cyan)] flex items-center justify-center text-4xl mb-6 shadow-lg shadow-[var(--accent-purple-glow)]">
                  🔮
                </div>
                <h2 className="text-2xl font-bold shimmer-text">Decoupled Generation Pipeline</h2>
                <p className="text-sm text-[var(--text-secondary)] mt-3 max-w-md leading-relaxed">
                  Pipeline moi theo 3 buoc: <span className="text-[var(--accent-purple)]">Qwen</span> →
                  <span className="text-[var(--accent-cyan)]"> Z-Image Turbo</span> →
                  <span className="text-[var(--accent-green)]"> Z-Image</span>.
                </p>
                <div className="mt-6 grid grid-cols-2 gap-3 text-left w-full max-w-sm">
                  {STEP_ORDER.map((step) => (
                    <div key={step} className="rounded-xl bg-[var(--bg-input)] p-3 border border-[var(--border-default)]">
                      <span className="text-lg">{STEP_INFO[step].icon}</span>
                      <p className="text-xs font-semibold text-[var(--text-primary)] mt-1">{STEP_INFO[step].label}</p>
                      <p className="text-xs text-[var(--text-muted)] mt-0.5">{STEP_INFO[step].model}</p>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-[var(--text-muted)] mt-6">
                  Nhap prompt ben trai, co the them reference image, sau do bam <strong className="text-[var(--accent-purple)]">Start Pipeline</strong>.
                </p>
              </div>
            )}
          </div>
        </div>

        {error && (
          <div className="animate-fade-in rounded-xl border border-[var(--accent-red)]/30 bg-[var(--accent-red)]/10 px-4 py-3 text-sm text-[var(--accent-red)]">
            Warning: {error}
            <button onClick={() => setError(null)} className="ml-3 underline text-xs opacity-70 hover:opacity-100">Dismiss</button>
          </div>
        )}
      </div>
    </main>
  );
}
