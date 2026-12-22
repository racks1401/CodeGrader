from datetime import datetime, timedelta, timezone
import json

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.models import Assignment, Course, Enrollment, SubmissionComment, TestCase, User
from app.services.grading import evaluate_submission


def seed_database(db: Session) -> None:
    if db.query(User).first() is not None:
        return

    now = datetime.now(timezone.utc)

    instructor = User(
        name="Prof. Ada Lovelace",
        email="instructor@codegrader.edu",
        password_hash=hash_password("instructor123"),
        role="instructor",
    )
    alice = User(
        name="Alice Chen",
        email="alice@codegrader.edu",
        password_hash=hash_password("student123"),
        role="student",
    )
    bob = User(
        name="Bob Patel",
        email="bob@codegrader.edu",
        password_hash=hash_password("student123"),
        role="student",
    )
    charlie = User(
        name="Charlie Kim",
        email="charlie@codegrader.edu",
        password_hash=hash_password("student123"),
        role="student",
    )
    db.add_all([instructor, alice, bob, charlie])
    db.flush()

    course = Course(
        code="CS101",
        title="Introduction to Algorithms",
        instructor_id=instructor.id,
        join_code="CS101LAB",
    )
    db.add(course)
    db.flush()

    for student in (alice, bob, charlie):
        db.add(Enrollment(course_id=course.id, student_id=student.id))
    db.flush()

    two_sum_starters = {
        "python": (
            "import sys\n"
            "lines = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]\n"
            "# Read target and nums, print 'i j' or '-1'\n"
        ),
        "node": (
            "const fs = require('fs');\n"
            "const lines = fs.readFileSync(0, 'utf8').trim().split(/\\r?\\n/);\n"
            "// Read target and nums, print 'i j' or '-1'\n"
        ),
        "java": (
            "import java.util.*;\n\n"
            "public class Main {\n"
            "  public static void main(String[] args) {\n"
            "    Scanner sc = new Scanner(System.in);\n"
            "    // Read target and nums, print 'i j' or '-1'\n"
            "  }\n"
            "}\n"
        ),
    }

    a1 = Assignment(
        course_id=course.id,
        title="Two Sum I/O",
        description=(
            "Read a target integer on the first line and space-separated integers on the second line.\n"
            "Print the 0-based indices `i j` (with `i < j`) of the unique pair whose values sum to target.\n"
            "Print `-1` if no valid pair exists."
        ),
        allowed_languages="python,node,java",
        time_limit_ms=3000,
        max_score=100.0,
        due_at=now + timedelta(days=7),
        is_published=True,
        comparator_type="whitespace_normalized",
        grace_minutes=15,
        late_penalty_per_day_pct=10.0,
        grading_policy="best",
        starter_code_json=json.dumps(two_sum_starters),
    )
    db.add(a1)
    db.flush()

    a1_tests = [
        ("Sample Basic Pair", "9\n2 7 11 15\n", "0 1", False, 20.0, 0),
        ("Sample Negative Numbers", "-3\n4 -7 1 5\n", "0 1", False, 20.0, 1),
        ("Hidden Duplicate Value", "6\n3 3\n", "0 1", True, 20.0, 2),
        ("Hidden No Solution", "10\n1 2 3 4\n", "-1", True, 20.0, 3),
        ("Hidden Larger Input", "100\n10 20 35 40 60 75\n", "3 4", True, 20.0, 4),
    ]
    for name, stdin_t, stdout_t, hidden, pts, idx in a1_tests:
        db.add(
            TestCase(
                assignment_id=a1.id,
                name=name,
                stdin_text=stdin_t,
                expected_stdout=stdout_t,
                is_hidden=hidden,
                points=pts,
                order_index=idx,
            )
        )

    a2 = Assignment(
        course_id=course.id,
        title="Balanced Brackets",
        description=(
            "Read a string containing brackets `()[]{}` and other characters.\n"
            "Print `VALID` if every opening bracket is closed in the correct nested order, otherwise print `INVALID`."
        ),
        allowed_languages="python,node,java",
        time_limit_ms=3000,
        max_score=100.0,
        due_at=now + timedelta(days=10),
        is_published=True,
        comparator_type="whitespace_normalized",
        grace_minutes=15,
        late_penalty_per_day_pct=10.0,
        grading_policy="best",
    )
    db.add(a2)
    db.flush()

    a2_tests = [
        ("Sample Simple Valid", "({[]})\n", "VALID", False, 20.0, 0),
        ("Sample Mismatched", "([)]\n", "INVALID", False, 20.0, 1),
        ("Hidden Empty String", "\n", "VALID", True, 20.0, 2),
        ("Hidden Unclosed Open", "(((\n", "INVALID", True, 20.0, 3),
        ("Hidden Code Snippet", "fn(a[0] + {b: 1})\n", "VALID", True, 20.0, 4),
    ]
    for name, stdin_t, stdout_t, hidden, pts, idx in a2_tests:
        db.add(
            TestCase(
                assignment_id=a2.id,
                name=name,
                stdin_text=stdin_t,
                expected_stdout=stdout_t,
                is_hidden=hidden,
                points=pts,
                order_index=idx,
            )
        )

    a3 = Assignment(
        course_id=course.id,
        title="Log Line Aggregator",
        description=(
            "Read an integer N followed by N log lines formatted as `LEVEL message`.\n"
            "Count occurrences of `INFO`, `WARN`, and `ERROR` and output one line:\n"
            "`INFO:<count> WARN:<count> ERROR:<count>`."
        ),
        allowed_languages="python,node,java",
        time_limit_ms=3000,
        max_score=100.0,
        due_at=now + timedelta(days=14),
        is_published=True,
        comparator_type="whitespace_normalized",
        grace_minutes=15,
        late_penalty_per_day_pct=10.0,
        grading_policy="best",
    )
    db.add(a3)
    db.flush()

    a3_tests = [
        ("Sample Mixed Logs", "4\nINFO boot\nWARN slow disk\nERROR timeout\nINFO ready\n", "INFO:2 WARN:1 ERROR:1", False, 20.0, 0),
        ("Sample Only Errors", "2\nERROR fail1\nERROR fail2\n", "INFO:0 WARN:0 ERROR:2", False, 20.0, 1),
        ("Hidden Zero Lines", "0\n", "INFO:0 WARN:0 ERROR:0", True, 20.0, 2),
        ("Hidden Unknown Level Ignored", "3\nDEBUG trace\nWARN mem\nINFO ok\n", "INFO:1 WARN:1 ERROR:0", True, 20.0, 3),
        ("Hidden Extra Spaces", "2\nINFO   started  \nERROR   crashed\n", "INFO:1 WARN:0 ERROR:1", True, 20.0, 4),
    ]
    for name, stdin_t, stdout_t, hidden, pts, idx in a3_tests:
        db.add(
            TestCase(
                assignment_id=a3.id,
                name=name,
                stdin_text=stdin_t,
                expected_stdout=stdout_t,
                is_hidden=hidden,
                points=pts,
                order_index=idx,
            )
        )

    db.commit()

    two_sum_pass = (
        "import sys\n"
        "lines = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]\n"
        "target = int(lines[0])\n"
        "nums = list(map(int, lines[1].split()))\n"
        "seen = {}\n"
        "ans = '-1'\n"
        "for i, x in enumerate(nums):\n"
        "    if target - x in seen:\n"
        "        ans = f'{seen[target - x]} {i}'\n"
        "        break\n"
        "    seen[x] = i\n"
        "print(ans)\n"
    )
    two_sum_partial = (
        "target = int(input())\n"
        "nums = list(map(int, input().split()))\n"
        "for i in range(len(nums)):\n"
        "    for j in range(i + 1, len(nums)):\n"
        "        if nums[i] + nums[j] == target:\n"
        "            print(i, j)\n"
        "            raise SystemExit(0)\n"
        "# forgot -1 for no solution\n"
    )
    brackets_pass = (
        "import sys\n"
        "s = sys.stdin.read().strip()\n"
        "pairs = {')': '(', ']': '[', '}': '{'}\n"
        "stack = []\n"
        "ok = True\n"
        "for ch in s:\n"
        "    if ch in '([{':\n"
        "        stack.append(ch)\n"
        "    elif ch in pairs:\n"
        "        if not stack or stack.pop() != pairs[ch]:\n"
        "            ok = False\n"
        "            break\n"
        "print('VALID' if ok and not stack else 'INVALID')\n"
    )

    two_sum_crash = (
        "target = int(input())\n"
        "nums = [int(x) for x in input().split()]\n"
        "seen = {}\n"
        "for i, x in enumerate(nums):\n"
        "    print(seen[target - x], i)\n"
        "    seen[x] = i\n"
    )
    brackets_renamed = (
        "from sys import stdin\n"
        "text = stdin.read().strip()\n"
        "matching = {')': '(', ']': '[', '}': '{'}\n"
        "opened = []\n"
        "good = True\n"
        "for c in text:\n"
        "    if c in '([{':\n"
        "        opened.append(c)\n"
        "    elif c in matching:\n"
        "        if not opened or opened.pop() != matching[c]:\n"
        "            good = False\n"
        "            break\n"
        "print('VALID' if good and not opened else 'INVALID')\n"
    )
    brackets_counting = (
        "s = input()\n"
        "balance = 0\n"
        "for ch in s:\n"
        "    if ch in '([{':\n"
        "        balance += 1\n"
        "    if ch in ')]}':\n"
        "        balance -= 1\n"
        "print('VALID' if balance == 0 else 'INVALID')\n"
    )
    logs_partial = (
        "n = int(input())\n"
        "counts = {'INFO': 0, 'WARN': 0, 'ERROR': 0}\n"
        "for _ in range(n):\n"
        "    level = input().split()[0]\n"
        "    counts[level] += 1\n"
        "print(' '.join(f'{k}:{v}' for k, v in counts.items()))\n"
    )

    def submit(assignment, student, code, hours_ago):
        return evaluate_submission(
            db, assignment, student, "python", code, submitted_at=now - timedelta(hours=hours_ago)
        )

    submit(a1, charlie, two_sum_crash, 52)
    submit(a1, bob, two_sum_crash, 49)
    submit(a1, alice, two_sum_pass, 47)
    partial = submit(a1, bob, two_sum_partial, 46)
    submit(a2, bob, brackets_counting, 28)
    submit(a2, alice, brackets_pass, 26)
    submit(a2, charlie, brackets_renamed, 22)
    submit(a3, alice, logs_partial, 3)

    db.add(
        SubmissionComment(
            submission_id=partial.id,
            author_id=instructor.id,
            line_number=8,
            comment_text="Right, the hidden test with no pair expects -1 here. Track whether you printed a match.",
        )
    )
    db.commit()
