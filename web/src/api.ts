/** 浏览器端 HTTP 客户端。统一拆 ApiResult，401 清会话。 */
import { clearSession, getToken } from "./auth";
import type { ResumeDraft } from "./types/profile";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ApiResult<T> = { code: number; message: string; data: T | null };

export type User = {
  id: number;
  email: string;
  nickname: string;
  is_active: boolean;
};

export type TokenData = {
  access_token: string;
  token_type: string;
  user: User;
};

export type InterviewListItem = {
  session_id: string;
  status: string;
  job_title: string;
  candidate_name: string | null;
  current_focus_name: string | null;
  question_count: number;
  completed_rounds: number;
  elapsed_minutes: number;
  created_at: string;
  updated_at: string;
};

export type InterviewTurn = {
  round: number;
  question: string;
  focus_name: string | null;
  answer: string | null;
  grade: string | null;
  grade_label: string | null;
  evaluation: string | null;
};

export type InterviewPublic = {
  session_id: string;
  status: string;
  awaiting_answer: boolean;
  current_question: string | null;
  expected_points: string[] | null;
  current_focus_name: string | null;
  intent: string | null;
  interview_stage?: string | null;
  question_count: number;
  completed_rounds: number;
  elapsed_minutes: number;
  last_grade: string | null;
  last_grade_label: string | null;
  last_eval_note: string | null;
  turns: InterviewTurn[];
};

export type ResumeDraftListItem = {
  resume_id: string;
  label: string;
  current_title: string | null;
  target_role: string | null;
  created_at: string;
};

export type JobDraftListItem = {
  job_id: string;
  title: string;
  created_at: string;
};

export type JobDraft = {
  job_id: string;
  job: {
    title: string;
    source_jd: string;
    source_title?: string;
  };
};

export type ReportPublic = {
  summary: string;
  match_grade: string;
  match_grade_label: string;
  match_comment: string;
  radar: { name: string; grade: string; evidence?: string | null }[];
  strengths: { title: string; detail: string }[];
  weaknesses: { title: string; detail: string }[];
  suggestions: { title: string; detail: string }[];
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  let body: ApiResult<T>;
  try {
    body = (await response.json()) as ApiResult<T>;
  } catch {
    throw new ApiError("服务无响应", response.status || 502);
  }
  if (response.status === 401) {
    clearSession();
    const stay = path.startsWith("/api/auth/login") || path.startsWith("/api/auth/register");
    if (!stay && location.pathname !== "/login") {
      location.assign("/login");
    }
  }
  if (body.code !== 200) {
    throw new ApiError(body.message || "请求失败", body.code || response.status);
  }
  return body.data as T;
}

export const api = {
  authConfig() {
    return request<{ dev_login_enabled: boolean }>("/api/auth/config");
  },
  devLogin() {
    return request<TokenData>("/api/auth/dev-login", { method: "POST" });
  },
  register(email: string, password: string, nickname: string) {
    return request<TokenData>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, nickname }),
    });
  },
  login(email: string, password: string) {
    return request<TokenData>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  logout() {
    return request<{ logged_out: boolean }>("/api/auth/logout", { method: "POST" });
  },
  me() {
    return request<User>("/api/auth/me");
  },
  listInterviews(status?: string) {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return request<InterviewListItem[]>(`/api/interviews${query}`);
  },
  parseResume(file: File) {
    const body = new FormData();
    body.set("file", file);
    return request<ResumeDraft>("/api/resumes", { method: "POST", body });
  },
  listResumes() {
    return request<ResumeDraftListItem[]>("/api/resumes");
  },
  getResume(resumeId: string) {
    return request<ResumeDraft>(`/api/resumes/${resumeId}`);
  },
  parseJob(title: string, description: string) {
    return request<{ job_id: string; job: { title: string } }>("/api/jobs", {
      method: "POST",
      body: JSON.stringify({ title, description }),
    });
  },
  listJobs() {
    return request<JobDraftListItem[]>("/api/jobs");
  },
  getJob(jobId: string) {
    return request<JobDraft>(`/api/jobs/${jobId}`);
  },
  parseMatch(resume_id: string, job_id: string) {
    return request<{ match_id: string }>("/api/matches", {
      method: "POST",
      body: JSON.stringify({ resume_id, job_id }),
    });
  },
  startInterview(resume_id: string, job_id: string, match_id: string) {
    return request<InterviewPublic>("/api/interviews", {
      method: "POST",
      body: JSON.stringify({ resume_id, job_id, match_id }),
    });
  },
  getInterview(id: string) {
    return request<InterviewPublic>(`/api/interviews/${id}`);
  },
  submitAnswer(id: string, answer: string) {
    return request<InterviewPublic>(`/api/interviews/${id}/answers`, {
      method: "POST",
      body: JSON.stringify({ answer }),
    });
  },
  endInterview(id: string) {
    return request<InterviewPublic>(`/api/interviews/${id}/end`, { method: "POST" });
  },
  discardInterview(id: string) {
    return request<null>(`/api/interviews/${id}`, { method: "DELETE" });
  },
  transcribeAudio(blob: Blob, filename = "speech.wav") {
    const body = new FormData();
    body.set("file", blob, filename);
    return request<{ text: string }>("/api/asr", { method: "POST", body });
  },
  getReport(id: string) {
    return request<ReportPublic>(`/api/interviews/${id}/report`);
  },
  generateReport(id: string) {
    return request<ReportPublic>(`/api/interviews/${id}/report`, { method: "POST" });
  },
};
