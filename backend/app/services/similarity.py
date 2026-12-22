import io
import json
import keyword
import re
import tokenize
from typing import NamedTuple

from sqlalchemy.orm import Session

from app.models import Assignment, Submission
from app.schemas import ComparedSubmissionOut, SimilarityComparisonOut, SimilarityPairOut

SHINGLE_SIZE = 5

_PY_WORDS = set(keyword.kwlist) | {
    "print", "input", "len", "range", "int", "str", "float", "list", "dict", "set", "map", "sys"
}
_C_LIKE_WORDS = {
    "import", "public", "class", "static", "void", "main", "int", "long", "double", "float", "char", "bool",
    "boolean", "String", "if", "else", "for", "while", "do", "switch", "case", "return", "break", "continue",
    "new", "const", "let", "var", "auto", "function", "true", "false", "null", "nullptr", "System", "out",
    "println", "console", "log", "include", "using", "namespace", "std", "cin", "cout", "endl", "printf",
    "scanf", "struct", "vector",
}
_C_LIKE_TOKEN = re.compile(
    r"(?P<skip>//[^\n]*|/\*.*?(?:\*/|\Z))"
    r"|(?P<text>\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)"
    r"|(?P<number>\d[\w.]*)"
    r"|(?P<name>[A-Za-z_$][\w$]*)"
    r"|(?P<symbol>==|!=|<=|>=|&&|\|\||\+\+|--|<<|>>|=>|\S)",
    re.DOTALL,
)

_PY_SKIPPED = {
    tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
    tokenize.ENCODING, tokenize.ENDMARKER,
}
_PY_TEXT = {tokenize.STRING} | {
    getattr(tokenize, name)
    for name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END")
    if hasattr(tokenize, name)
}


class Token(NamedTuple):
    text: str
    line: int
    is_name: bool = False


def _tokenize_python(source: str) -> list[Token]:
    tokens: list[Token] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            line = tok.start[0]
            if tok.type in _PY_SKIPPED:
                continue
            if tok.type == tokenize.NAME:
                tokens.append(Token(tok.string, line, tok.string not in _PY_WORDS))
            elif tok.type in _PY_TEXT:
                tokens.append(Token("STR", line))
            elif tok.type == tokenize.NUMBER:
                tokens.append(Token("NUM", line))
            else:
                tokens.append(Token(tok.string, line))
    except (tokenize.TokenError, SyntaxError):
        return _tokenize_c_like(re.sub(r"#.*", "", source), _PY_WORDS)
    return tokens


def _tokenize_c_like(source: str, words: set[str] = _C_LIKE_WORDS) -> list[Token]:
    tokens: list[Token] = []
    line, last = 1, 0
    for match in _C_LIKE_TOKEN.finditer(source):
        line += source.count("\n", last, match.start())
        last = match.start()
        kind = match.lastgroup
        if kind == "skip":
            continue
        if kind == "text":
            tokens.append(Token("STR", line))
        elif kind == "number":
            tokens.append(Token("NUM", line))
        else:
            tokens.append(Token(match.group(), line, kind == "name" and match.group() not in words))
    return tokens


def tokenize_source(source: str, language: str) -> list[Token]:
    return _tokenize_python(source) if language == "python" else _tokenize_c_like(source)


def build_shingles(tokens: list[Token], k: int = SHINGLE_SIZE) -> dict[tuple[str, ...], set[int]]:
    """Map each run of k tokens to its lines. Names are numbered per run, so renaming changes nothing."""
    shingles: dict[tuple[str, ...], set[int]] = {}
    if not tokens:
        return shingles
    for i in range(max(1, len(tokens) - k + 1)):
        window = tokens[i : i + k]
        numbering: dict[str, str] = {}
        key = tuple(
            numbering.setdefault(tok.text, f"ID{len(numbering)}") if tok.is_name else tok.text for tok in window
        )
        shingles.setdefault(key, set()).update(tok.line for tok in window)
    return shingles


def _starter_shingles(assignment: Assignment) -> dict[str, set[tuple[str, ...]]]:
    starters = json.loads(assignment.starter_code_json or "{}")
    return {lang: set(build_shingles(tokenize_source(code, lang))) for lang, code in starters.items()}


def _own_shingles(submission: Submission, starters: dict[str, set[tuple[str, ...]]]):
    given = starters.get(submission.language, set())
    shingles = build_shingles(tokenize_source(submission.source_code, submission.language))
    return {key: lines for key, lines in shingles.items() if key not in given}


def _jaccard(a: dict, b: dict) -> tuple[float, int]:
    union = len(a.keys() | b.keys())
    shared = len(a.keys() & b.keys())
    return (round(shared / union, 4) if union else 0.0), shared


def compute_assignment_similarity(
    db: Session, assignment: Assignment, min_similarity: float = 0.0
) -> list[SimilarityPairOut]:
    submissions = (
        db.query(Submission)
        .filter(Submission.assignment_id == assignment.id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
    )
    latest: dict[int, Submission] = {}
    for sub in submissions:
        latest.setdefault(sub.student_id, sub)

    starters = _starter_shingles(assignment)
    selected = [(sub, _own_shingles(sub, starters)) for sub in latest.values()]

    pairs: list[SimilarityPairOut] = []
    for i, (a, shingles_a) in enumerate(selected):
        for b, shingles_b in selected[i + 1 :]:
            if a.language != b.language:
                continue
            score, shared = _jaccard(shingles_a, shingles_b)
            if score < min_similarity:
                continue
            pairs.append(
                SimilarityPairOut(
                    submission_a_id=a.id,
                    student_a_id=a.student_id,
                    student_a_name=a.student.name,
                    student_a_email=a.student.email,
                    submission_b_id=b.id,
                    student_b_id=b.student_id,
                    student_b_name=b.student.name,
                    student_b_email=b.student.email,
                    language_a=a.language,
                    language_b=b.language,
                    similarity_score=score,
                    shared_shingles=shared,
                )
            )
    pairs.sort(key=lambda p: p.similarity_score, reverse=True)
    return pairs


def compare_submissions(assignment: Assignment, a: Submission, b: Submission) -> SimilarityComparisonOut:
    starters = _starter_shingles(assignment)
    shingles_a, shingles_b = _own_shingles(a, starters), _own_shingles(b, starters)
    score, _ = _jaccard(shingles_a, shingles_b)
    shared = shingles_a.keys() & shingles_b.keys()

    def side(sub: Submission, shingles: dict) -> ComparedSubmissionOut:
        return ComparedSubmissionOut(
            submission_id=sub.id,
            student_name=sub.student.name,
            student_email=sub.student.email,
            submitted_at=sub.submitted_at,
            source_code=sub.source_code,
            matching_lines=sorted(set().union(*(shingles[key] for key in shared))),
        )

    return SimilarityComparisonOut(
        language=a.language, similarity_score=score, a=side(a, shingles_a), b=side(b, shingles_b)
    )
