import io
import keyword
import re
import tokenize

from sqlalchemy.orm import Session

from app.models import Submission
from app.schemas import SimilarityPairOut

_PY_KEYWORDS = set(keyword.kwlist) | {
    "print", "input", "len", "range", "int", "str", "float", "list", "dict", "set", "map", "sys"
}
_C_LIKE_KEYWORDS = {
    "import", "public", "class", "static", "void", "main", "int", "long", "double", "boolean",
    "String", "if", "else", "for", "while", "return", "break", "continue", "new", "const", "let",
    "var", "function", "true", "false", "null", "System", "out", "println", "console", "log",
}


def _tokenize_python_normalized(source: str) -> list[str]:
    tokens: list[str] = []
    ident_map: dict[str, str] = {}
    try:
        tok_gen = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_str, _, _, _ in tok_gen:
            if tok_type in (
                tokenize.COMMENT,
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENCODING,
                tokenize.ENDMARKER,
            ):
                continue
            if tok_type == tokenize.NAME:
                if tok_str in _PY_KEYWORDS:
                    tokens.append(tok_str)
                else:
                    if tok_str not in ident_map:
                        ident_map[tok_str] = f"ID{len(ident_map)}"
                    tokens.append(ident_map[tok_str])
            elif tok_type == tokenize.STRING:
                tokens.append("STR")
            elif tok_type == tokenize.NUMBER:
                tokens.append("NUM")
            else:
                tokens.append(tok_str)
        if tokens:
            return tokens
    except tokenize.TokenError:
        pass
    return _tokenize_generic_normalized(source)


def _tokenize_generic_normalized(source: str) -> list[str]:
    no_block = re.sub(r"/\*.*?\*/", " ", source, flags=re.DOTALL)
    no_comments = re.sub(r"(//|#).*?$", " ", no_block, flags=re.MULTILINE)
    raw_tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|==|!=|<=|>=|&&|\|\||[^\s]", no_comments)
    tokens: list[str] = []
    ident_map: dict[str, str] = {}
    for tok in raw_tokens:
        if re.match(r"^\d", tok):
            tokens.append("NUM")
        elif re.match(r"^[A-Za-z_]", tok):
            if tok in _C_LIKE_KEYWORDS or tok in _PY_KEYWORDS:
                tokens.append(tok)
            else:
                if tok not in ident_map:
                    ident_map[tok] = f"ID{len(ident_map)}"
                tokens.append(ident_map[tok])
        else:
            tokens.append(tok)
    return tokens


def normalize_code_tokens(source: str, language: str) -> list[str]:
    if language == "python":
        return _tokenize_python_normalized(source)
    return _tokenize_generic_normalized(source)


def build_shingles(tokens: list[str], k: int = 5) -> set[tuple[str, ...]]:
    if not tokens:
        return set()
    if len(tokens) <= k:
        return {tuple(tokens)}
    return {tuple(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def compute_assignment_similarity(
    db: Session,
    assignment_id: int,
    min_similarity: float = 0.0,
) -> list[SimilarityPairOut]:
    subs = (
        db.query(Submission)
        .filter(Submission.assignment_id == assignment_id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
        .all()
    )

    # Latest submission per student
    latest_by_student: dict[int, Submission] = {}
    for s in subs:
        if s.student_id not in latest_by_student:
            latest_by_student[s.student_id] = s

    selected = list(latest_by_student.values())
    shingle_map = {
        s.id: build_shingles(normalize_code_tokens(s.source_code, s.language))
        for s in selected
    }

    pairs: list[SimilarityPairOut] = []
    for i in range(len(selected)):
        for j in range(i + 1, len(selected)):
            sub_a = selected[i]
            sub_b = selected[j]
            sh_a = shingle_map[sub_a.id]
            sh_b = shingle_map[sub_b.id]
            union = sh_a | sh_b
            if not union:
                score = 0.0
                shared = 0
            else:
                inter = sh_a & sh_b
                shared = len(inter)
                score = round(shared / len(union), 4)

            if score >= min_similarity:
                pairs.append(
                    SimilarityPairOut(
                        submission_a_id=sub_a.id,
                        student_a_id=sub_a.student_id,
                        student_a_name=sub_a.student.name if sub_a.student else f"Student {sub_a.student_id}",
                        student_a_email=sub_a.student.email if sub_a.student else "",
                        submission_b_id=sub_b.id,
                        student_b_id=sub_b.student_id,
                        student_b_name=sub_b.student.name if sub_b.student else f"Student {sub_b.student_id}",
                        student_b_email=sub_b.student.email if sub_b.student else "",
                        language_a=sub_a.language,
                        language_b=sub_b.language,
                        similarity_score=score,
                        shared_shingles=shared,
                    )
                )

    pairs.sort(key=lambda p: p.similarity_score, reverse=True)
    return pairs
