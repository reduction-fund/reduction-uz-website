"""Проверка загружаемых видеофайлов: расширение, размер и сигнатура формата."""

from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.template.defaultfilters import filesizeformat

VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".webm"}
# MP4/MOV (ISO BMFF) — коробка в начале файла; WebM — заголовок EBML.
ISO_BMFF_BOXES = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"}
EBML_MAGIC = b"\x1a\x45\xdf\xa3"


def max_video_size() -> int:
    return int(getattr(settings, "VIDEO_MAX_UPLOAD_MB", 300)) * 1024 * 1024


def validate_video_file(file):
    ext = Path(file.name).suffix.lower()
    if ext not in VIDEO_EXTENSIONS:
        raise ValidationError("Загрузите видео в формате MP4 (лучше всего), MOV или WebM.")
    limit = max_video_size()
    if file.size is not None and file.size > limit:
        raise ValidationError(
            f"Файл слишком большой ({filesizeformat(file.size)}). Максимум — {filesizeformat(limit)}. "
            "Сожмите видео (например, в 1080p) или разделите его на части."
        )
    position = file.tell() if hasattr(file, "tell") else 0
    file.seek(0)
    head = file.read(12)
    file.seek(position)
    if ext == ".webm":
        valid = head[:4] == EBML_MAGIC
    else:
        valid = len(head) >= 8 and head[4:8] in ISO_BMFF_BOXES
    if not valid:
        raise ValidationError("Файл не похож на видео указанного формата. Проверьте файл и загрузите его снова.")
