export type Role = "instructor" | "student";

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Course {
  id: number;
  code: string;
  title: string;
  instructor_id: number;
  instructor_name?: string | null;
  student_count: number;
  assignment_count: number;
  created_at: string;
}

export interface Enrollment {
  id: number;
  course_id: number;
  student_id: number;
  student_name: string;
  student_email: string;
  created_at: string;
}

export interface TestCase {
  id: number;
  assignment_id: number;
  name: string;
  stdin_text: string | null;
  expected_stdout: string | null;
  is_hidden: boolean;
  points: number;
  order_index: number;
}

export interface Assignment {
  id: number;
  course_id: number;
  title: string;
  description: string;
  allowed_languages: string[];
  time_limit_ms: number;
  max_score: number;
  due_at: string | null;
  is_published: boolean;
  created_at: string;
  test_cases: TestCase[];
}

export interface SubmissionResult {
  id: number;
  test_case_id: number;
  test_case_name: string;
  is_hidden: boolean;
  status: string;
  stdin_text: string | null;
  expected_stdout: string | null;
  actual_stdout: string | null;
  stderr_excerpt: string;
  duration_ms: number;
  points_awarded: number;
  max_points: number;
}

export interface Submission {
  id: number;
  assignment_id: number;
  student_id: number;
  student_name?: string | null;
  student_email?: string | null;
  language: string;
  source_code: string;
  status: string;
  total_score: number;
  max_score: number;
  compile_error_excerpt: string;
  submitted_at: string;
  results: SubmissionResult[];
}

export interface GradebookEntry {
  student_id: number;
  student_name: string;
  student_email: string;
  assignment_id: number;
  assignment_title: string;
  submission_count: number;
  best_score: number;
  latest_score: number;
  max_score: number;
  latest_status: string | null;
  latest_submitted_at: string | null;
}
