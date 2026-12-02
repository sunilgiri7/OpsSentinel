import io

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from openpyxl import Workbook

from documents import service
from foundation.team import create_workspace


class IntakeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("owner-docs")
        self.ws = create_workspace(self.user, "Docs (synthetic)", "INR", "Asia/Kolkata")

    def workbook(self):
        wb = Workbook()
        sheet = wb.active
        sheet.title = "Equipment"
        sheet.append(["Asset ID", "Type", "Site"])
        sheet.append(["HVAC-A01", "Split AC", "Tower A"])
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    def test_excel_annexure_is_read_sheet_by_sheet(self):
        document, _ = service.ingest(self.ws, raw=self.workbook(), filename="annexure.xlsx", kind="annexure", actor=self.user)
        self.assertEqual(document.status, "parsed")
        page = document.pages.get()
        self.assertIn("HVAC-A01 | Split AC | Tower A", page.text)

    def test_unsupported_and_executable_files_get_plain_messages(self):
        with self.assertRaisesMessage(ValidationError, "Upload a PDF, Word, Excel, image or text file."):
            service.ingest(self.ws, raw=b"\x00\x01binary", filename="x.bin", kind="other", actor=self.user)
        with self.assertRaisesMessage(ValidationError, "Executable files are not accepted."):
            service.ingest(self.ws, raw=b"MZ" + b"\x00" * 40, filename="x.pdf", kind="other", actor=self.user)

    def test_scanned_image_asks_for_manual_entry_in_plain_words(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        document, _ = service.ingest(self.ws, raw=png, filename="scan.png", kind="contract", actor=self.user)
        self.assertEqual(document.status, "needs_manual")
        self.assertIn("scanned image", document.error)
        self.assertNotIn("OCR", document.error)
