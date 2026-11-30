import type {
  Assignment,
  Course,
  Enrollment,
  GradebookEntry,
  Submission,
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
      // ignore json parse failure
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  login(email: string, password: string): Promise<TokenResponse> {
    return request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },

  register(name: string, email: string, password: string, role: "instructor" | "student"): Promise<TokenResponse> {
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

  deleteTestCase(testCaseId: number): Promise<void> {
    return request(`/api/test-cases/${testCaseId}`, { method: "DELETE" });
  },

  submitSolution(assignmentId: number, language: string, sourceCode: string): Promise<Submission> {
    return request(`/api/assignments/${assignmentId}/submissions`, {
      method: "POST",
      body: JSON.stringify({ language, source_code: sourceCode }),
    });
  },

  listSubmissions(assignmentId: number): Promise<Submission[]> {
    return request(`/api/assignments/${assignmentId}/submissions`);
  },

  getGradebook(courseId: number): Promise<GradebookEntry[]> {
    return request(`/api/courses/${courseId}/gradebook`);
  },
};
