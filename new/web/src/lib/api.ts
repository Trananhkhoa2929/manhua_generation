/**
 * API client for the Decoupled Pipeline backend.
 * All image data is raw bytes (base64), never URLs to disk.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001";

export type StepName = "enhance" | "generate" | "refine";
export type StepStatus = "pending" | "running" | "completed" | "skipped" | "failed";

export interface StepResult {
  step: StepName;
  status: StepStatus;
  image_b64: string | null;
  enhanced_prompts: Record<string, string> | null;
  error: string | null;
  duration_ms: number | null;
}

export interface PipelineSession {
  session_id: string;
  prompt: string;
  negative_prompt: string;
  aspect_ratio: string;
  seed: number;
  reference_image_b64: string | null;
  steps_enabled: Record<string, boolean>;
  steps: Record<string, StepResult>;
  current_step: StepName | null;
  created_at: string;
}

export interface CreatePipelineRequest {
  prompt: string;
  negative_prompt?: string;
  reference_image_b64?: string;
  aspect_ratio?: string;
  seed?: number;
  enable_enhance?: boolean;
  enable_generate?: boolean;
  enable_refine?: boolean;
}

export interface StepRunRequest {
  prompt_override?: string;
  comment?: string;
}

export async function createPipeline(req: CreatePipelineRequest): Promise<{ session_id: string; session: PipelineSession }> {
  const res = await fetch(`${API_BASE}/v1/pipeline/create`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) throw new Error(`Create pipeline failed: ${res.status}`);
  return res.json();
}

export async function getPipeline(sessionId: string): Promise<PipelineSession> {
  const res = await fetch(`${API_BASE}/v1/pipeline/${sessionId}`);
  if (!res.ok) throw new Error(`Get pipeline failed: ${res.status}`);
  return res.json();
}

export async function runStep(sessionId: string, step: StepName, req?: StepRunRequest): Promise<StepResult> {
  const res = await fetch(`${API_BASE}/v1/pipeline/${sessionId}/step/${step}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req || {}),
  });
  if (!res.ok) throw new Error(`Run step failed: ${res.status}`);
  return res.json();
}

export async function advancePipeline(sessionId: string): Promise<PipelineSession> {
  const res = await fetch(`${API_BASE}/v1/pipeline/${sessionId}/advance`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Advance failed: ${res.status}`);
  return res.json();
}

export const STEP_INFO: Record<StepName, { label: string; model: string; description: string; icon: string }> = {
  enhance: {
    label: "Prompt Enhance",
    model: "Qwen-Chat",
    description: "AI rewrites your prompt into model-optimized descriptions",
    icon: "🧠",
  },
  generate: {
    label: "Initial Image",
    model: "Z-Image-Turbo",
    description: "First pass from prompt or prompt plus reference image",
    icon: "👤",
  },
  refine: {
    label: "Final Refine",
    model: "Z-Image",
    description: "Texture, skin detail, realistic light and final polish",
    icon: "💎",
  },
};

export const STEP_ORDER: StepName[] = ["enhance", "generate", "refine"];
