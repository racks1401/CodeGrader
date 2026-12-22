import io
import json
from pathlib import PurePosixPath
import re
import zipfile
import zlib

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Assignment, TestCase
from app.schemas import TestCaseCreate


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _safe_zip_member(name: str) -> str:
    path = PurePosixPath(name.replace("\\", "/").lstrip("/"))
    if ".." in path.parts or path.is_absolute():
        raise _bad_request(f"Unsafe path in ZIP archive: {name}")
    return path.as_posix()


def _read_members(zip_bytes: bytes) -> dict[str, str]:
    if len(zip_bytes) > settings.max_zip_bytes:
        raise _bad_request(f"ZIP archive exceeds max size ({settings.max_zip_bytes} bytes)")
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            files = [info for info in zf.infolist() if not info.is_dir()]
            if sum(info.file_size for info in files) > settings.max_zip_bytes * 4:
                raise _bad_request("Uncompressed ZIP contents exceed safety limit")
            return {
                _safe_zip_member(info.filename): zf.read(info).decode("utf-8-sig", errors="replace")
                for info in files
            }
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError) as exc:
        raise _bad_request("The ZIP file is damaged, encrypted or not a ZIP file") from exc


def _pair_files_by_name(members: dict[str, str]) -> list[dict]:
    """Pair input_1.txt with output_1.txt, or 1.in with 1.out, when there is no manifest."""
    inputs: dict[tuple[str, str], str] = {}
    outputs: dict[tuple[str, str], str] = {}
    for name in members:
        path = PurePosixPath(name)
        folder = path.parent.as_posix()
        if match := re.fullmatch(r"(input|output)[_-]?(.+)\.txt", path.name, re.IGNORECASE):
            side = inputs if match[1].lower() == "input" else outputs
            side[(folder, match[2])] = name
        elif match := re.fullmatch(r"(.+)\.(in|out|ans)", path.name, re.IGNORECASE):
            side = inputs if match[2].lower() == "in" else outputs
            side[(folder, match[1])] = name

    def natural(key: tuple[str, str]) -> list[tuple[int, int | str]]:
        return [(0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", "/".join(key)) if p]

    return [
        {
            "name": f"Test {key[1]}",
            "input_file": inputs[key],
            "output_file": outputs[key],
            "is_hidden": "hidden" in "/".join(key).lower(),
        }
        for key in sorted(inputs.keys() & outputs.keys(), key=natural)
    ]


def _read_manifest(members: dict[str, str], replace_existing: bool) -> tuple[list, bool]:
    if "manifest.json" not in members:
        entries = _pair_files_by_name(members)
        if not entries:
            raise _bad_request(
                "No tests found. Add manifest.json, or name files input_1.txt / output_1.txt or 1.in / 1.out"
            )
        return entries, replace_existing
    try:
        manifest = json.loads(members["manifest.json"])
    except json.JSONDecodeError as exc:
        raise _bad_request(f"Invalid manifest.json: {exc}") from exc
    if isinstance(manifest, dict):
        replace_existing = manifest.get("replace", replace_existing) is True
        manifest = manifest.get("test_cases")
    if not isinstance(manifest, list) or not manifest:
        raise _bad_request("manifest.json must provide a non-empty test_cases list")
    return manifest, replace_existing


def import_test_cases_from_zip(
    db: Session,
    assignment: Assignment,
    zip_bytes: bytes,
    replace_existing: bool = False,
) -> list[TestCase]:
    members = _read_members(zip_bytes)
    entries, replace = _read_manifest(members, replace_existing)
    next_order = 0 if replace else next_order_index(assignment)

    created: list[TestCase] = []
    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            raise _bad_request(f"Test case entry #{idx + 1} must be an object")
        if not item.get("input_file") or not item.get("output_file"):
            raise _bad_request(f"Test case entry #{idx + 1} requires 'input_file' and 'output_file'")
        texts = []
        for key in ("input_file", "output_file"):
            member = _safe_zip_member(str(item[key]))
            if member not in members:
                raise _bad_request(f"Missing file in ZIP: {member}")
            texts.append(members[member])
        try:
            parsed = TestCaseCreate(
                name=str(item.get("name") or f"Test {idx + 1}")[:120],
                stdin_text=texts[0],
                expected_stdout=texts[1],
                is_hidden=item.get("is_hidden", False),
                points=item.get("points", 10.0),
                order_index=item.get("order_index", next_order + idx),
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            raise _bad_request(f"Test case entry #{idx + 1}, {first['loc'][0]}: {first['msg']}") from exc
        created.append(TestCase(**parsed.model_dump()))

    if replace:
        assignment.test_cases.clear()
    assignment.test_cases.extend(created)
    return created


def next_order_index(assignment: Assignment) -> int:
    return max((tc.order_index for tc in assignment.test_cases), default=-1) + 1
