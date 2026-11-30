import io
import json
from pathlib import PurePosixPath
import zipfile

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Assignment, TestCase


def _safe_zip_member(name: str) -> str:
    norm = name.replace("\\", "/").lstrip("/")
    p = PurePosixPath(norm)
    if ".." in p.parts or p.is_absolute():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsafe path in ZIP archive: {name}",
        )
    return p.as_posix()


def import_test_cases_from_zip(
    db: Session,
    assignment: Assignment,
    zip_bytes: bytes,
    replace_existing: bool = False,
) -> list[TestCase]:
    if len(zip_bytes) > settings.max_zip_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ZIP archive exceeds max size ({settings.max_zip_bytes} bytes)",
        )

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ZIP file")

    with zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > settings.max_zip_bytes * 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uncompressed ZIP contents exceed safety limit",
            )

        members: dict[str, bytes] = {}
        for info in zf.infolist():
            if info.is_dir():
                continue
            safe_name = _safe_zip_member(info.filename)
            members[safe_name] = zf.read(info.filename)

        manifest_bytes = members.get("manifest.json")
        if manifest_bytes is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ZIP archive must contain a top-level manifest.json",
            )

        try:
            manifest = json.loads(manifest_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid manifest.json: {exc}",
            )

        if isinstance(manifest, dict):
            replace_flag = bool(manifest.get("replace", replace_existing))
            entries = manifest.get("test_cases")
        elif isinstance(manifest, list):
            replace_flag = replace_existing
            entries = manifest
        else:
            entries = None
            replace_flag = replace_existing

        if not isinstance(entries, list) or len(entries) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="manifest.json must provide a non-empty test_cases list",
            )

        parsed_cases: list[TestCase] = []
        base_order = 0 if replace_flag else (len(assignment.test_cases) + 1)

        for idx, item in enumerate(entries):
            if not isinstance(item, dict):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Test case entry #{idx} must be an object",
                )
            input_file = item.get("input_file")
            output_file = item.get("output_file")
            if not input_file or not output_file:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Test case entry #{idx} requires 'input_file' and 'output_file'",
                )
            safe_in = _safe_zip_member(str(input_file))
            safe_out = _safe_zip_member(str(output_file))
            if safe_in not in members:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Missing input file in ZIP: {safe_in}",
                )
            if safe_out not in members:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Missing output file in ZIP: {safe_out}",
                )

            name = str(item.get("name") or f"Test {idx + 1}").strip()[:120]
            points = float(item.get("points", 10.0))
            if points < 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Negative points are invalid for test '{name}'",
                )
            is_hidden = bool(item.get("is_hidden", False))
            order_index = int(item.get("order_index", base_order + idx))

            parsed_cases.append(
                TestCase(
                    assignment_id=assignment.id,
                    name=name,
                    stdin_text=members[safe_in].decode("utf-8", errors="replace"),
                    expected_stdout=members[safe_out].decode("utf-8", errors="replace"),
                    is_hidden=is_hidden,
                    points=points,
                    order_index=order_index,
                )
            )

        if replace_flag:
            db.query(TestCase).filter(TestCase.assignment_id == assignment.id).delete()

        for tc in parsed_cases:
            db.add(tc)

        db.commit()
        for tc in parsed_cases:
            db.refresh(tc)
        return parsed_cases
