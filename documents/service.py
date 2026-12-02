"""Secure-by-default document intake: validate, hash, store privately, parse text by page."""
import hashlib
import io
import zipfile

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from activity.service import record
from .models import Document, DocumentPage, DocumentReceipt

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_BYTES = 25 * 1024 * 1024
MAX_PAGES = 200
DOCX_CHUNK = 30  # paragraphs per logical "page" for DOCX source references


def sniff(raw, filename):
    """Detect type from magic bytes, not the client's declared MIME."""
    name = filename.lower()
    if raw.startswith(b"%PDF-"):
        return "application/pdf"
    if raw.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = {n.lower() for n in archive.namelist()}
                if len(names) > 2000 or sum(i.file_size for i in archive.infolist()) > 100 * 1024 * 1024:
                    raise ValidationError("Archive exceeds unpacking limits.")
                if any("vbaproject" in n for n in names):
                    raise ValidationError("Macro-enabled documents are not accepted.")
                if "word/document.xml" in names:
                    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                if "xl/workbook.xml" in names:
                    if any("externallinks/" in n for n in names):
                        raise ValidationError("Use a workbook without links to other files.")
                    return XLSX
        except zipfile.BadZipFile as exc:
            raise ValidationError("Unreadable archive.") from exc
        raise ValidationError("Unsupported archive type.")
    if raw.startswith((b"\x89PNG", b"\xff\xd8\xff")):
        return "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg"
    if raw.startswith((b"MZ", b"\x7fELF", b"#!")):
        raise ValidationError("Executable files are not accepted.")
    if name.endswith((".txt", ".md", ".eml", ".csv")):
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("Text files must be UTF-8.") from exc
        return "text/plain"
    raise ValidationError("Upload a PDF, Word, Excel, image or text file.")


def extract_pages(raw, mime):
    """Return (pages, parser) or raise ValidationError. Images need OCR, which is not installed."""
    if mime == "application/pdf":
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise ValidationError("Password-protected PDFs need an unlocked copy.")
            if len(reader.pages) > MAX_PAGES:
                raise ValidationError(f"PDF exceeds {MAX_PAGES} pages; split it before upload.")
            return [(page.extract_text() or "").strip() for page in reader.pages], "pypdf"
        except PdfReadError as exc:
            raise ValidationError("The PDF could not be read.") from exc
    if mime.endswith("wordprocessingml.document"):
        import docx
        document = docx.Document(io.BytesIO(raw))
        lines = [p.text for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
        pages = ["\n".join(lines[i:i + DOCX_CHUNK]) for i in range(0, len(lines), DOCX_CHUNK)] or [""]
        return pages, "python-docx"
    if mime == XLSX:
        from openpyxl import load_workbook
        try:
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        except Exception as exc:  # corrupt or unsupported workbook
            raise ValidationError("The Excel file could not be read.") from exc
        pages = []
        try:
            for sheet in workbook.worksheets[:20]:
                lines = []
                for index, row in enumerate(sheet.iter_rows(values_only=True)):
                    if index >= 5000:
                        break
                    cells = ["" if c is None else str(c).strip() for c in row]
                    if any(cells):
                        lines.append(f"{sheet.title}: " + " | ".join(cells).rstrip(" |") if index == 0 else " | ".join(cells).rstrip(" |"))
                pages.append("\n".join(lines))
        finally:
            workbook.close()
        return pages or [""], "openpyxl"
    if mime == "text/plain":
        text = raw.decode("utf-8")
        pages = [p.strip() for p in text.split("\f")] if "\f" in text else [text.strip()]
        return pages, "text"
    return [], "none"


@transaction.atomic
def ingest(workspace, *, raw, filename, kind, actor=None, channel="upload", sender="", synthetic=False):
    if kind not in Document.Kind.values:
        raise ValidationError("Choose a document type.")
    if not raw or len(raw) > MAX_BYTES:
        raise ValidationError("Files must be between 1 byte and 25 MB.")
    mime = sniff(raw, filename)
    digest = hashlib.sha256(raw).hexdigest()
    document = Document.objects.select_for_update().filter(workspace=workspace, sha256=digest).first()
    duplicate = document is not None
    if not duplicate:
        document = Document(workspace=workspace, title=filename[:200], kind=kind, sha256=digest,
                            size=len(raw), mime=mime, synthetic=synthetic)
        document.blob.save(digest, ContentFile(raw), save=False)
        try:
            pages, parser = extract_pages(raw, mime)
        except ValidationError as exc:
            document.status, document.error, pages, parser = Document.Status.NEEDS_MANUAL, " ".join(exc.messages), [], "failed"
        else:
            readable = sum(len(p) for p in pages)
            document.status = Document.Status.PARSED if readable > 20 else Document.Status.NEEDS_MANUAL
            if document.status == Document.Status.NEEDS_MANUAL and not document.error:
                document.error = "This looks like a scanned image, so its text can't be read automatically. Enter the terms by hand, or upload a text-based copy."
        document.parser = parser
        document.page_count = len(pages)
        document.save()
        DocumentPage.objects.bulk_create([
            DocumentPage(document=document, number=i, text=text) for i, text in enumerate(pages, 1)
        ])
    DocumentReceipt.objects.create(document=document, channel=channel, filename=filename[:200],
                                   sender=sender[:200], received_by=actor, received_at=timezone.now())
    record(workspace, "document.duplicate_receipt" if duplicate else "document.received", document,
           f"{'Received a copy of a file we already have:' if duplicate else 'Received'} {document.title}", actor=actor,
           channel=channel, doc_kind=document.kind, status=document.status)
    return document, duplicate
