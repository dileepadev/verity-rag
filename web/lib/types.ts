// The API's responses (src/verity_rag/api/schemas.py).

export type Box = { page: number; x0: number; y0: number; x1: number; y1: number };

export type Source = {
  id: string; // "S1", the label answers cite
  chunk_id: string;
  document_id: string;
  document: string;
  section: string | null;
  page_start: number;
  page_end: number;
  effective_date: string | null;
  url: string | null;
  text: string;
  boxes: Box[];
};

export type Verified = "supported" | "partial" | "unsupported" | "unchecked";
export type Sentence = { text: string; citations: string[]; verified: Verified };
export type SearchOnlyReason = "generation_off" | "daily_limit" | "llm_unavailable";

export type Meta = {
  trace_id: string;
  mode: "answer" | "search_only";
  reason: SearchOnlyReason | null;
  sources: Source[];
  degraded: string[];
};

export type Models = {
  embedding: string;
  reranker: string | null;
  generator: string | null;
  verifier: string | null;
};

export type Done = {
  trace_id: string;
  mode: "answer" | "search_only";
  reason: SearchOnlyReason | null;
  abstained: boolean;
  gate: "retrieval" | "model" | "verifier" | null;
  answer: string | null;
  sentences: Sentence[];
  sources: Source[];
  closest: Source[];
  models?: Models; // an API from before this field may still be running during a deploy
  usage: { input_tokens: number; output_tokens: number } | null;
  latency_ms: number;
  ttft_ms: number | null;
};

export type ApiEvent =
  | { name: "meta"; data: Meta }
  | { name: "token"; data: { text: string } }
  | { name: "verification"; data: { sentences: Sentence[] } }
  | { name: "done"; data: Done }
  | { name: "error"; data: { code: string; message: string } };

export type PageImage = { url: string; scale: number; page: number; page_count: number };

export type FeedbackReason =
  | "wrong"
  | "missing_citation"
  | "should_have_answered"
  | "should_have_refused"
  | "other";
