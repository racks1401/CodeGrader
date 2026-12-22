import { clearSession, getToken, SESSION_ENDED } from "./session";
import type {
  Assignment,
  AssignmentAnalytics,
  AssignmentSettings,
  BulkEnrollResult,
  Course,
  CustomRun,
  DryRunOut,
  Enrollment,
  GradebookEntry,
  Meta,
  RegradeRun,
  Role,
  SimilarityComparison,
  SimilarityPair,
  Submission,
  SubmissionComment,
  SubmissionSummary,
  TestCase,
  TestCaseInput,
  TokenResponse,
  User,
} from "./types";

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers = new Headers();
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers,
      body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Could not reach the server, check your connection");
  }
  if (res.ok) return res;
  if (res.status === 401 && token) {
    clearSession();
    window.dispatchEvent(new Event(SESSION_ENDED));
  }
  const data = await res.json().catch(() => null);
  throw new Error(typeof data?.detail === "string" ? data.detail : `Request failed (${res.status})`);
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await send(method, path, body);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

const get = <T>(path: string) => json<T>("GET", path);
const post = <T>(path: string, body?: unknown) => json<T>("POST", path, body);
const patch = <T>(path: string, body: unknown) => json<T>("PATCH", path, body);
const del = (path: string) => json<void>("DELETE", path);

export interface GradeInput {
  manual_adjustment_points: number;
  override_score: number | null;
  clear_override: boolean;
  override_reason: string;
}

export const api = {
  meta: () => get<Meta>("/api/meta"),

  login: (email: string, password: string) =>
    post<TokenResponse>("/api/auth/login", { email, password }),
  register: (body: {
    name: string;
    email: string;
    password: string;
    role: Role;
    instructor_code: string;
  }) => post<TokenResponse>("/api/auth/register", body),
  me: () => get<User>("/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    post<void>("/api/auth/password", { current_password, new_password }),

  listCourses: () => get<Course[]>("/api/courses"),
  getCourse: (id: number) => get<Course>(`/api/courses/${id}`),
  createCourse: (code: string, title: string) => post<Course>("/api/courses", { code, title }),
  renameCourse: (id: number, title: string) => patch<Course>(`/api/courses/${id}`, { title }),
  deleteCourse: (id: number) => del(`/api/courses/${id}`),
  joinCourse: (join_code: string) => post<Course>("/api/courses/join", { join_code }),
  resetJoinCode: (id: number) => post<Course>(`/api/courses/${id}/join-code`),

  listEnrollments: (courseId: number) => get<Enrollment[]>(`/api/courses/${courseId}/enrollments`),
  enrollStudents: (courseId: number, emails: string[]) =>
    post<BulkEnrollResult>(`/api/courses/${courseId}/enrollments/bulk`, { emails }),
  removeEnrollment: (courseId: number, studentId: number) =>
    del(`/api/courses/${courseId}/enrollments/${studentId}`),

  listAssignments: (courseId: number) => get<Assignment[]>(`/api/courses/${courseId}/assignments`),
  getAssignment: (id: number) => get<Assignment>(`/api/assignments/${id}`),
  createAssignment: (courseId: number, body: AssignmentSettings & { is_published: boolean }) =>
    post<Assignment>(`/api/courses/${courseId}/assignments`, body),
  updateAssignment: (id: number, body: Partial<AssignmentSettings> & { is_published?: boolean }) =>
    patch<Assignment>(`/api/assignments/${id}`, body),
  deleteAssignment: (id: number) => del(`/api/assignments/${id}`),

  addTestCase: (assignmentId: number, body: TestCaseInput) =>
    post<TestCase>(`/api/assignments/${assignmentId}/test-cases`, body),
  updateTestCase: (id: number, body: Partial<TestCaseInput>) =>
    patch<TestCase>(`/api/test-cases/${id}`, body),
  deleteTestCase: (id: number) => del(`/api/test-cases/${id}`),
  uploadTestCasesZip: (assignmentId: number, file: File, replace: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("replace", String(replace));
    return post<TestCase[]>(`/api/assignments/${assignmentId}/test-cases/upload-zip`, form);
  },

  submit: (assignmentId: number, language: string, source_code: string) =>
    post<Submission>(`/api/assignments/${assignmentId}/submissions`, { language, source_code }),
  dryRun: (assignmentId: number, language: string, source_code: string) =>
    post<DryRunOut>(`/api/assignments/${assignmentId}/dry-run`, { language, source_code }),
  runCustom: (assignmentId: number, language: string, source_code: string, stdin_text: string) =>
    post<CustomRun>(`/api/assignments/${assignmentId}/run`, { language, source_code, stdin_text }),

  listSubmissions: (assignmentId: number) =>
    get<SubmissionSummary[]>(`/api/assignments/${assignmentId}/submissions`),
  getSubmission: (id: number) => get<Submission>(`/api/submissions/${id}`),
  saveGrade: (id: number, body: GradeInput) =>
    patch<Submission>(`/api/submissions/${id}/manual-grade`, body),
  addComment: (id: number, line_number: number, comment_text: string) =>
    post<SubmissionComment>(`/api/submissions/${id}/comments`, { line_number, comment_text }),
  deleteComment: (id: number) => del(`/api/comments/${id}`),

  regrade: (assignmentId: number, reason: string) =>
    post<RegradeRun>(`/api/assignments/${assignmentId}/regrade`, { reason }),
  listRegradeRuns: (assignmentId: number) =>
    get<RegradeRun[]>(`/api/assignments/${assignmentId}/regrade-runs`),
  getSimilarity: (assignmentId: number, min: number) =>
    get<SimilarityPair[]>(`/api/assignments/${assignmentId}/similarity?min_similarity=${min}`),
  compare: (assignmentId: number, a: number, b: number) =>
    get<SimilarityComparison>(`/api/assignments/${assignmentId}/similarity/compare?a=${a}&b=${b}`),
  getAnalytics: (assignmentId: number) =>
    get<AssignmentAnalytics>(`/api/assignments/${assignmentId}/analytics`),

  getGradebook: (courseId: number) => get<GradebookEntry[]>(`/api/courses/${courseId}/gradebook`),
  getMyGrades: (courseId: number) => get<GradebookEntry[]>(`/api/courses/${courseId}/my-grades`),
  exportGradebook: async (courseId: number, format: "csv" | "grid" | "json") =>
    (await send("GET", `/api/courses/${courseId}/gradebook/export?format=${format}`)).blob(),
};
