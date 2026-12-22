import math


VALID_COMPARATORS = ("exact", "whitespace_normalized", "unordered_lines", "float_tolerance")


def normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _drop_final_newline(text: str) -> str:
    return normalize_line_endings(text).removesuffix("\n")


def normalize_whitespace(text: str) -> str:
    lines = normalize_line_endings(text).split("\n")
    return "\n".join(line.rstrip() for line in lines).strip()


def _parse_float(token: str) -> float | None:
    try:
        return float(token)
    except ValueError:
        return None


def _tokens_match_float(actual_tok: str, expected_tok: str, epsilon: float) -> bool:
    exp_val = _parse_float(expected_tok)
    act_val = _parse_float(actual_tok)
    if exp_val is None or act_val is None:
        return actual_tok == expected_tok
    if math.isnan(exp_val) or math.isnan(act_val):
        return False
    if math.isinf(exp_val) or math.isinf(act_val):
        return exp_val == act_val
    return math.isclose(act_val, exp_val, rel_tol=epsilon, abs_tol=epsilon)


def compare_outputs(
    actual: str,
    expected: str,
    comparator_type: str = "whitespace_normalized",
    float_epsilon: float = 1e-6,
) -> bool:
    mode = comparator_type or "whitespace_normalized"

    if mode == "exact":
        return _drop_final_newline(actual) == _drop_final_newline(expected)

    if mode == "whitespace_normalized":
        return normalize_whitespace(actual) == normalize_whitespace(expected)

    if mode == "unordered_lines":
        act_lines = sorted(
            line.strip() for line in normalize_line_endings(actual).split("\n") if line.strip()
        )
        exp_lines = sorted(
            line.strip() for line in normalize_line_endings(expected).split("\n") if line.strip()
        )
        return act_lines == exp_lines

    if mode == "float_tolerance":
        act_tokens = normalize_whitespace(actual).split()
        exp_tokens = normalize_whitespace(expected).split()
        if len(act_tokens) != len(exp_tokens):
            return False
        eps = max(float_epsilon, 0.0)
        return all(_tokens_match_float(a, e, eps) for a, e in zip(act_tokens, exp_tokens))

    raise ValueError(f"Unknown comparator_type: {comparator_type}")
