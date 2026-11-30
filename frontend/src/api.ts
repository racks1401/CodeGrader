import type {
  Assignment,
  AssignmentAnalytics,
  ComparatorType,
  Course,
  DryRunOut,
  Enrollment,
  GradebookEntry,
  GradingPolicy,
  RegradeRun,
  SimilarityPair,
  Submission,
  SubmissionComment,
  TestCase,
  TokenResponse,
  User,
} from "./types";

const TOKEN_KEY = "codegrader_token";
const USER_KEY = "codegrader_user";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): User | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function storeAuth(token: string, user: User): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

async function requestText(path: string): Promise<string> {
  const token = getStoredToken();
  const headers = new Headers();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(path, { headers });
  if (!res.ok) {
    throw new Error(`Export failed (${res.status})`);
  }
  return await res.text();
}

export const api = {
  login(email: string, password: string): Promise<TokenResponse> {
    return request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },

  register(
    name: string,
    email: string,
    password: string,
    role: "instructor" | "student"
  ): Promise<TokenResponse> {
    return request("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password, role }),
    });
  },

  me(): Promise<User> {
    return request("/api/auth/me");
  },

  listCourses(): Promise<Course[]> {
    return request("/api/courses");
  },

  createCourse(code: string, title: string): Promise<Course> {
    return request("/api/courses", {
      method: "POST",
      body: JSON.stringify({ code, title }),
    });
  },

  listEnrollments(courseId: number): Promise<Enrollment[]> {
    return request(`/api/courses/${courseId}/enrollments`);
  },

  enrollStudent(courseId: number, email: string): Promise<Enrollment> {
    return request(`/api/courses/${courseId}/enrollments`, {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },

  removeEnrollment(courseId: number, studentId: number): Promise<void> {
    return request(`/api/courses/${courseId}/enrollments/${studentId}`, {
      method: "DELETE",
    });
  },

  listAssignments(courseId: number): Promise<Assignment[]> {
    return request(`/api/courses/${courseId}/assignments`);
  },

  getAssignment(assignmentId: number): Promise<Assignment> {
    return request(`/api/assignments/${assignmentId}`);
  },

  createAssignment(
    courseId: number,
    payload: {
      title: string;
      description: string;
      allowed_languages: string[];
      time_limit_ms: number;
      max_score: number;
      due_at: string | null;
      is_published: boolean;
      comparator_type?: ComparatorType;
      float_epsilon?: number;
      grace_minutes?: number;
      late_penalty_per_day_pct?: number;
      hard_cutoff_at?: string | null;
      grading_policy?: GradingPolicy;
      starter_code?: Record<string, string>;
      test_cases: Array<{
        name: string;
        stdin_text: string;
        expected_stdout: string;
        is_hidden: boolean;
        points: number;
        order_index: number;
      }>;
    }
  ): Promise<Assignment> {
    return request(`/api/courses/${courseId}/assignments`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  addTestCase(
    assignmentId: number,
    payload: {
      name: string;
      stdin_text: string;
      expected_stdout: string;
      is_hidden: boolean;
      points: number;
      order_index: number;
    }
  ): Promise<TestCase> {
    return request(`/api/assignments/${assignmentId}/test-cases`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  uploadTestCasesZip(assignmentId: number, file: File, replace: boolean): Promise<TestCase[]> {
    const form = new FormData();
    form.append("file", file);
    form.append("replace", String(replace));
    return request(`/api/assignments/${assignmentId}/test-cases/upload-zip`, {
      method: "POST",
      body: form,
    });
  },

  deleteTestCase(testCaseId: number): Promise<void> {
    return request(`/api/test-cases/${testCaseId}`, { method: "DELETE" });
  },

  submitSolution(assignmentId: number, language: string, sourceCode: string): Promise<Submission> {
    return request(`/api/assignments/${assignmentId}/submissions`, {
      method: "POST",
      body: JSON.stringify({ language, source_code: sourceCode }),
    });
  },

  dryRun(assignmentId: number, language: string, sourceCode: string): Promise<DryRunOut> {
    return request(`/api/assignments/${assignmentId}/dry-run`, {
      method: "POST",
      body: JSON.stringify({ language, source_code: sourceCode }),
    });
  },

  listSubmissions(assignmentId: number): Promise<Submission[]> {
    return request(`/api/assignments/${assignmentId}/submissions`);
  },

  updateManualGrade(
    submissionId: number,
    payload: {
      manual_adjustment_points?: number;
      override_score?: number | null;
      clear_override?: boolean;
      override_reason?: string;
    }
  ): Promise<Submission> {
    return request(`/api/submissions/${submissionId}/manual-grade`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  addSubmissionComment(
    submissionId: number,
    lineNumber: number,
    commentText: string
  ): Promise<SubmissionComment> {
    return request(`/api/submissions/${submissionId}/comments`, {
      method: "POST",
      body: JSON.stringify({ line_number: lineNumber, comment_text: commentText }),
    });
  },

  deleteSubmissionComment(commentId: number): Promise<void> {
    return request(`/api/comments/${commentId}`, { method: "DELETE" });
  },

  triggerRegrade(assignmentId: number, reason: string): Promise<RegradeRun> {
    return request(`/api/assignments/${assignmentId}/regrade`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
  },

  listRegradeRuns(assignmentId: number): Promise<RegradeRun[]> {
    return request(`/api/assignments/${assignmentId}/regrade-runs`);
  },

  getSimilarity(assignmentId: number, minSimilarity = 0): Promise<SimilarityPair[]> {
    return request(`/api/assignments/${assignmentId}/similarity?min_similarity=${minSimilarity}`);
  },

  getAnalytics(assignmentId: number): Promise<AssignmentAnalytics> {
    return request(`/api/assignments/${assignmentId}/analytics`);
  },

  getGradebook(courseId: number): Promise<GradebookEntry[]> {
    return request(`/api/courses/${courseId}/gradebook`);
  },

  exportGradebookCsv(courseId: number): Promise<string> {
    return requestText(`/api/courses/${courseId}/gradebook/export?format=csv`);
  },

  exportGradebookJson(courseId: number): Promise<GradebookEntry[]> {
    return request(`/api/courses/${courseId}/gradebook/export?format=json`);
  },
};
