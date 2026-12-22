export type Role = "instructor" | "student";

export type ComparatorType =
  | "exact"
  | "whitespace_normalized"
  | "unordered_lines"
  | "float_tolerance";

export type GradingPolicy = "best" | "latest";

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  created_at: string;
}

export interface Language {
  id: string;
  label: string;
  available: boolean;
}

export interface Meta {
  languages: Language[];
  demo_accounts: boolean;
  instructor_code_required: boolean;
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
  join_code: string | null;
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

export interface BulkEnrollResult {
  enrolled: Enrollment[];
  already_enrolled: string[];
  not_found: string[];
}

export interface TestCaseInput {
  name: string;
  stdin_text: string;
  expected_stdout: string;
  is_hidden: boolean;
  points: number;
  order_index?: number;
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

export interface AssignmentSettings {
  title: string;
  description: string;
  allowed_languages: string[];
  time_limit_ms: number;
  due_at: string | null;
  comparator_type: ComparatorType;
  float_epsilon: number;
  grace_minutes: number;
  late_penalty_per_day_pct: number;
  hard_cutoff_at: string | null;
  grading_policy: GradingPolicy;
  starter_code: Record<string, string>;
  max_attempts: number | null;
}

export interface Assignment extends AssignmentSettings {
  id: number;
  course_id: number;
  course_code: string;
  course_title: string;
  max_score: number;
  is_published: boolean;
  created_at: string;
  stale_submission_count: number;
  test_cases: TestCase[];
}

export interface Mark {
  name: string;
  status: string;
  is_hidden: boolean;
}

export interface CustomRun {
  status: string;
  compile_error_excerpt: string;
  stdout: string;
  stderr: string;
  duration_ms: number;
  peak_memory_kb: number;
  output_truncated: boolean;
}

export interface SubmissionSummary {
  id: number;
  assignment_id: number;
  student_id: number;
  student_name: string;
  student_email: string;
  language: string;
  status: string;
  total_score: number;
  max_score: number;
  late_penalty_pct: number;
  is_late: boolean;
  late_days: number;
  has_override: boolean;
  comment_count: number;
  submitted_at: string;
  marks: Mark[];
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
  output_truncated: boolean;
  peak_memory_kb: number;
}

export interface SubmissionComment {
  id: number;
  submission_id: number;
  author_id: number;
  author_name: string;
  line_number: number;
  comment_text: string;
  created_at: string;
}

export interface Submission {
  id: number;
  assignment_id: number;
  student_id: number;
  student_name: string;
  student_email: string;
  language: string;
  source_code: string;
  status: string;
  total_score: number;
  max_score: number;
  raw_score: number;
  late_penalty_pct: number;
  final_score: number;
  is_late: boolean;
  late_days: number;
  manual_adjustment_points: number;
  override_score: number | null;
  override_reason: string;
  compile_error_excerpt: string;
  submitted_at: string;
  results: SubmissionResult[];
  comments: SubmissionComment[];
}

export interface DryRunOut {
  assignment_id: number;
  language: string;
  status: string;
  compile_error_excerpt: string;
  public_score: number;
  public_max_score: number;
  results: SubmissionResult[];
}

export interface RegradeDiff {
  id: number;
  submission_id: number;
  student_id: number;
  student_name: string;
  student_email: string;
  old_status: string;
  new_status: string;
  old_raw_score: number;
  new_raw_score: number;
  old_final_score: number;
  new_final_score: number;
}

export interface RegradeRun {
  id: number;
  assignment_id: number;
  triggered_by_id: number;
  triggered_by_name: string;
  reason: string;
  total_submissions: number;
  changed_count: number;
  created_at: string;
  diffs: RegradeDiff[];
}

export interface SimilarityPair {
  submission_a_id: number;
  student_a_id: number;
  student_a_name: string;
  student_a_email: string;
  submission_b_id: number;
  student_b_id: number;
  student_b_name: string;
  student_b_email: string;
  language_a: string;
  language_b: string;
  similarity_score: number;
  shared_shingles: number;
}

export interface ComparedSubmission {
  submission_id: number;
  student_name: string;
  student_email: string;
  submitted_at: string;
  source_code: string;
  matching_lines: number[];
}

export interface SimilarityComparison {
  language: string;
  similarity_score: number;
  a: ComparedSubmission;
  b: ComparedSubmission;
}

export interface TestCaseStat {
  test_case_id: number;
  name: string;
  is_hidden: boolean;
  points: number;
  total_runs: number;
  pass_count: number;
  fail_count: number;
  timeout_count: number;
  runtime_error_count: number;
  pass_rate_pct: number;
  avg_duration_ms: number;
}

export interface AssignmentAnalytics {
  assignment_id: number;
  assignment_title: string;
  total_submissions: number;
  enrolled_count: number;
  submitted_count: number;
  average_score_pct: number | null;
  median_score_pct: number | null;
  score_buckets: number[];
  status_counts: Record<string, number>;
  hardest_test_case_name: string | null;
  hardest_test_pass_rate_pct: number | null;
  test_stats: TestCaseStat[];
}

export interface GradebookEntry {
  student_id: number;
  student_name: string;
  student_email: string;
  assignment_id: number;
  assignment_title: string;
  grading_policy: string;
  submission_id: number | null;
  submission_count: number;
  raw_score: number;
  late_penalty_pct: number;
  final_score: number;
  manual_adjustment_points: number;
  effective_score: number;
  best_score: number;
  latest_score: number;
  max_score: number;
  latest_status: string | null;
  latest_submitted_at: string | null;
  marks: Mark[];
}
