import base64
import hashlib
import io
import os
import uuid

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import RequestEntityTooLarge, UnsupportedMediaType

MAX_FILE_SIZE = 20 * 1024 * 1024
MAX_PDF_PAGES = 10

MAX_IMAGE_EDGE = 1600
JPEG_QUALITY = 90

RENDER_SCALE = 3.0

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}

MAGIC_BYTES = (
    (b"%PDF-", "application/pdf"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"RIFF", "image/webp"),
)

# dua belahan halaman, supaya teks dapat resolusi lebih besar tanpa
# mengasumsikan posisi field tertentu
CROP_BANDS = {
    "top_half": (0.00, 0.50),
    "bottom_half": (0.50, 1.00),
}


def calculate_sha256(file: FileStorage) -> str:
    sha256_hash = hashlib.sha256()
    file.seek(0)
    for byte_block in iter(lambda: file.read(4096), b""):
        sha256_hash.update(byte_block)
    file.seek(0)
    return sha256_hash.hexdigest()


def _detect_mime(header: bytes) -> str | None:
    for magic, mime in MAGIC_BYTES:
        if not header.startswith(magic):
            continue
        if mime == "image/webp" and header[8:12] != b"WEBP":
            continue
        return mime
    return None


def count_pdf_pages(path: str) -> int:
    pdf = pdfium.PdfDocument(path)
    try:
        return len(pdf)
    finally:
        pdf.close()


def validate_and_save_file(
    file: FileStorage, upload_dir: str
) -> tuple[str, str, str, int, int]:
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)

    if file_size > MAX_FILE_SIZE:
        raise RequestEntityTooLarge(
            f"Ukuran file melebihi batas 20MB (Terdeteksi: {file_size / (1024 * 1024):.2f}MB)."
        )

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaType("Ekstensi file tidak didukung.")

    header = file.read(2048)
    file.seek(0)

    detected_mime = _detect_mime(header)
    if not detected_mime:
        raise UnsupportedMediaType(
            "Tipe file (magic bytes) tidak dikenali. File berpotensi diubah."
        )

    file_hash = calculate_sha256(file)

    os.makedirs(upload_dir, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}{ext}"
    storage_path = os.path.join(upload_dir, safe_filename)
    file.save(storage_path)

    page_count = 0
    if detected_mime == "application/pdf":
        try:
            page_count = count_pdf_pages(storage_path)
        except Exception as exc:  # PDF rusak
            os.remove(storage_path)
            raise UnsupportedMediaType("PDF tidak dapat dibaca.") from exc

        if page_count > MAX_PDF_PAGES:
            os.remove(storage_path)
            raise RequestEntityTooLarge(
                f"PDF memiliki {page_count} halaman, melebihi batas {MAX_PDF_PAGES}."
            )

    return storage_path, file_hash, detected_mime, file_size, page_count


def _fit(img: Image.Image, max_edge: int = MAX_IMAGE_EDGE) -> Image.Image:
    if img.mode != "RGB":
        img = img.convert("RGB")
    longest = max(img.size)
    if longest <= max_edge:
        return img
    ratio = max_edge / longest
    new_size = (max(1, int(img.width * ratio)), max(1, int(img.height * ratio)))
    return img.resize(new_size, Image.LANCZOS)


def _to_base64(img: Image.Image) -> str:
    buffered = io.BytesIO()
    img.save(buffered, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


def _render_first_page(file_path: str) -> tuple[Image.Image, int]:
    pdf = pdfium.PdfDocument(file_path)
    try:
        page_count = len(pdf)
        page = pdf.get_page(0)
        try:
            pil_image = _fit(page.render(scale=RENDER_SCALE).to_pil())
        finally:
            page.close()
        return pil_image, page_count
    finally:
        pdf.close()


def extract_crop_images(file_path: str, mime_type: str) -> tuple[dict[str, str], dict]:
    if mime_type == "application/pdf":
        pil_image, page_count = _render_first_page(file_path)
    else:
        with Image.open(file_path) as raw:
            pil_image = _fit(ImageOps.exif_transpose(raw))
        page_count = 1

    width, height = pil_image.size

    images = {"full": _to_base64(pil_image)}
    for name, (top_frac, bottom_frac) in CROP_BANDS.items():
        box = (0, int(height * top_frac), width, int(height * bottom_frac))
        images[name] = _to_base64(pil_image.crop(box))

    meta = {
        "page_count": page_count,
        "width": width,
        "height": height,
        "mime_type": mime_type,
    }
    return images, meta


def render_preview_png(file_path: str, mime_type: str, max_edge: int = 1200) -> bytes:
    """Halaman pertama sebagai PNG untuk pratinjau di frontend."""
    if mime_type == "application/pdf":
        pdf = pdfium.PdfDocument(file_path)
        try:
            page = pdf.get_page(0)
            try:
                image = _fit(page.render(scale=2.0).to_pil(), max_edge)
            finally:
                page.close()
        finally:
            pdf.close()
    else:
        with Image.open(file_path) as raw:
            image = _fit(ImageOps.exif_transpose(raw), max_edge)

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
