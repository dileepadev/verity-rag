import { readEvents } from "./sse.ts";
import type { ApiEvent, FeedbackReason, PageImage } from "./types.ts";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);

/** A failure with a message that can be shown as it is. */
export class ApiError extends Error {}

const FAILED = "The service can't be reached. Check your connection and try again.";

async function request(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new ApiError(FAILED);
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  // A 422's detail is a list of field errors, not a sentence.
  throw new ApiError(typeof body?.detail === "string" ? body.detail : FAILED);
}

function post(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

/** Starts the service, which sleeps when nobody uses it. The reply doesn't matter. */
export function wake(): void {
  fetch(`${API_URL}/openapi.json`, { mode: "no-cors" }).catch(() => undefined);
}

export async function* ask(question: string, signal: AbortSignal): AsyncGenerator<ApiEvent> {
  const response = await post("/v1/ask", { question }, signal);
  if (!response.body) throw new ApiError(FAILED);
  yield* readEvents(response.body);
}

export async function pageImage(documentId: string, page: number): Promise<PageImage> {
  return (await request(`/v1/documents/${documentId}/pages/${page}`)).json();
}

export async function sendFeedback(feedback: {
  trace_id: string;
  rating: "up" | "down";
  reason?: FeedbackReason;
  comment?: string;
}): Promise<void> {
  await post("/v1/feedback", feedback);
}
