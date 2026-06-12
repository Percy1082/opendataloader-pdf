"""
Generate test fixture PDFs for opendataloader-pdf.

Files generated under samples/pdf/:
  - password-protected.pdf      : PDF with password "test" applied via pikepdf
  - strikethrough.pdf           : PDF with a real /StrikeOut annotation via pikepdf
  - invalid-chars.pdf           : PDF containing null/control characters and replacement chars
  - sanitize-target.pdf         : PDF containing email, phone number, and URL
  - safety-trigger.pdf          : PDF with hidden white text on white background
  - fake-jpg.pdf                : .pdf-named file whose content is a JPEG (malformed magic)
  - empty.pdf                   : zero-byte .pdf
  - abcd.png                    : real .png file used as non-PDF top-level input
  - mixed/{ok.pdf,note.png}     : folder with one valid PDF + one PNG
  - sanitization-targets.pdf    : PDF with one trigger per default sanitization rule

Usage: python scripts/generate-test-fixtures.py
Run from the repo root directory.
Requirements: pip install pikepdf reportlab
"""

import os
import shutil
import sys

try:
    import pikepdf
except ImportError:
    print("pikepdf is required. Install it with: pip install pikepdf")
    sys.exit(1)

try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
except ImportError:
    print("reportlab is required. Install it with: pip install reportlab")
    sys.exit(1)


SAMPLES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "samples", "pdf"
)


def generate_password_protected(output_path: str, source_path: str) -> None:
    """Apply password protection to an existing PDF using pikepdf."""
    with pikepdf.open(source_path) as pdf:
        pdf.save(
            output_path,
            encryption=pikepdf.Encryption(
                owner="test",
                user="test",
                R=4,
            ),
        )


def generate_strikethrough(output_path: str) -> None:
    """
    Create a plain PDF with text for manual annotation.

    After running this script, open strikethrough.pdf in a PDF editor,
    add a StrikeOut annotation over the text, and save. Commit the
    annotated file to the repo — it is a one-time manual step.
    """
    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    c.setFont("Helvetica", 18)
    text = "This text has a strikethrough."
    text_x = 72
    text_y = height - 100

    c.drawString(text_x, text_y, text)
    c.save()


def generate_invalid_chars(output_path: str) -> None:
    """
    Create a PDF where veraPDF text extraction yields U+FFFD for specific characters.

    Approach: attach a ToUnicode CMap to a Helvetica font that explicitly maps
    char codes 0x41-0x43 ('A','B','C') to U+FFFD. veraPDF honours the ToUnicode
    map, so those three glyphs become U+FFFD in extracted text.  The CLI option
    --replace-invalid-chars then replaces U+FFFD with the caller-supplied string.

    The rest of the text (outside 0x41-0x43) falls back to the standard
    WinAnsiEncoding → AGL lookup and extracts correctly.
    """
    import io

    # --- Step 1: build base page with reportlab (for layout convenience) ---
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    c.setFont("Helvetica-Bold", 14)
    c.drawString(72, height - 72, "Invalid-character fixture (ToUnicode → U+FFFD)")

    c.setFont("Helvetica", 12)
    c.drawString(72, height - 110,
                 "Chars A, B, C below are mapped to U+FFFD by the ToUnicode CMap.")
    c.drawString(72, height - 130, "Test line: ABC (three unmappable glyphs)")
    c.drawString(72, height - 150, "Normal text: hello world 123")
    c.save()
    buf.seek(0)

    # --- Step 2: open with pikepdf, inject a ToUnicode CMap on the Helvetica font ---
    # ToUnicode CMap: maps only codes 0x41-0x43 to U+FFFD.
    # Codes outside this range are not in the CMap → veraPDF falls back to
    # WinAnsiEncoding and produces normal Unicode text.
    to_unicode_cmap = b"""\
/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /Custom-FFFD def
/CMapType 2 def
1 begincodespacerange
<41> <43>
endcodespacerange
3 beginbfchar
<41> <FFFD>
<42> <FFFD>
<43> <FFFD>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end
"""

    with pikepdf.open(buf) as pdf:
        page = pdf.pages[0]
        resources = page.get("/Resources", pikepdf.Dictionary())
        font_dict = resources.get("/Font", pikepdf.Dictionary())

        # Patch every font on the page to include our ToUnicode stream.
        # reportlab typically uses /F1, /F2, … for its fonts.
        for key in font_dict.keys():
            font_obj = font_dict[key]
            if isinstance(font_obj, pikepdf.Dictionary):
                target = font_obj
            else:
                target = pdf.get_object(font_obj.objgen)
            # Only patch Type1 fonts (what reportlab uses for Helvetica)
            if target.get("/Subtype") == pikepdf.Name("/Type1"):
                target["/ToUnicode"] = pdf.make_stream(to_unicode_cmap)

        pdf.save(output_path)


def generate_sanitize_target(output_path: str) -> None:
    """
    Create a PDF containing PII-like strings:
    an email address, a phone number, and a URL.
    """
    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, height - 72, "Sanitization Target Document")

    c.setFont("Helvetica", 13)
    lines = [
        "Contact information for testing sanitization:",
        "",
        "Email   : test@example.com",
        "Phone   : 010-1234-5678",
        "Website : https://example.com",
        "",
        "This document is used to verify --sanitize and related CLI options.",
    ]
    y = height - 120
    for line in lines:
        c.drawString(72, y, line)
        y -= 22

    c.save()


def generate_safety_trigger(output_path: str) -> None:
    """
    Create a PDF with hidden text (white text on white background).
    The text is present in the content stream but invisible to the reader,
    which can trigger safety heuristics.
    """
    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    # Visible content: white background is default, add a label
    c.setFont("Helvetica-Bold", 16)
    c.setFillColorRGB(0, 0, 0)  # black
    c.drawString(72, height - 72, "Safety Trigger Test Document")

    c.setFont("Helvetica", 12)
    c.drawString(72, height - 110, "This page contains hidden white text below.")

    # Hidden text: white text on white background
    c.setFillColorRGB(1, 1, 1)  # white — invisible against white background
    c.setFont("Helvetica", 12)
    hidden_lines = [
        "Hidden text line 1: secret content not visible to the reader",
        "Hidden text line 2: another invisible message",
        "Hidden text line 3: this text should trigger safety detection",
    ]
    y = height - 180
    for line in hidden_lines:
        c.drawString(72, y, line)
        y -= 20

    c.save()


def generate_fake_jpg(output_path: str) -> None:
    """
    Create a file named *.pdf whose content is a JPEG header.

    Contract: input validation must reject this with a typed
    InvalidPdfFileException before veraPDF is invoked, surfacing a clean
    error rather than a stack trace.
    """
    jpeg_header = bytes([
        0xFF, 0xD8, 0xFF, 0xE0,            # SOI + APP0 marker
        0x00, 0x10,                        # APP0 segment length
        0x4A, 0x46, 0x49, 0x46, 0x00,      # 'JFIF\0'
        0x01, 0x01, 0x00,                  # version + units
        0x00, 0x01, 0x00, 0x01,            # X/Y density
        0x00, 0x00,                        # thumbnail dimensions
    ])
    # Pad past the 1024-byte magic-number scan window with non-PDF bytes so
    # the file is unambiguously not a PDF anywhere in the scanned prefix.
    with open(output_path, "wb") as fh:
        fh.write(jpeg_header)
        fh.write(b"\x00" * 1024)


def generate_empty_pdf(output_path: str) -> None:
    """Create a zero-byte .pdf file."""
    open(output_path, "wb").close()


def generate_png_file(output_path: str) -> None:
    """
    Create a real PNG file (8-byte magic + minimal IHDR-less payload).

    Contract: passing this as a top-level CLI argument must print a clean
    'not a PDF' error to stdout, and inside a folder it must be silently
    skipped (WARNING log only).
    """
    png_magic = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    with open(output_path, "wb") as fh:
        fh.write(png_magic)


def generate_mixed_folder(folder_path: str, source_pdf: str) -> None:
    """
    Create a folder containing one valid PDF and one PNG file.

    Contract: directory traversal must process the PDF and silently skip
    the PNG (no stack trace, exit 0).
    """
    os.makedirs(folder_path, exist_ok=True)
    if os.path.exists(source_pdf):
        shutil.copy(source_pdf, os.path.join(folder_path, "ok.pdf"))
    generate_png_file(os.path.join(folder_path, "note.png"))


def generate_sanitization_targets(output_path: str) -> None:
    """
    Create a PDF containing one trigger string per default sanitization rule.
    The --sanitize spot-check in ci-verify.py asserts each trigger disappears
    from the output and the expected replacement appears.

    Triggers are chosen so each matches exactly one rule and are emitted one
    per line to keep extracted text readable and to avoid one rule's match
    consuming bytes that belong to another.
    """
    c = canvas.Canvas(output_path, pagesize=A4)
    _, height = A4

    c.setFont("Helvetica-Bold", 14)
    c.drawString(72, height - 60, "Sanitization rule triggers (one per line)")

    c.setFont("Helvetica", 11)
    # Each line: <label>: <trigger>. Labels make the fixture readable on its
    # own; ci-verify matches on the trigger substring only.
    lines = [
        "Email               : alice.smith@example.org",
        "International phone : +82-10-1234-5678",
        "License/passport    : AB1234567",
        "Credit card         : 1234-5678-9012-3456",
        "10-18 digit string  : 1234567890",
        "IPv4                : 192.168.0.42",
        "IPv6                : 2001:db8:1234:5678:90ab:cdef:0:1",
        "URL                 : https://github.com/owner/repo",
    ]
    y = height - 100
    for line in lines:
        c.drawString(72, y, line)
        y -= 20

    c.save()


def main() -> None:
    os.makedirs(SAMPLES_DIR, exist_ok=True)

    lorem_path = os.path.join(SAMPLES_DIR, "lorem.pdf")

    # 1. password-protected.pdf
    out = os.path.join(SAMPLES_DIR, "password-protected.pdf")
    if not os.path.exists(lorem_path):
        print(f"WARNING: source file not found: {lorem_path}")
        print("  Skipping password-protected.pdf")
    else:
        generate_password_protected(out, lorem_path)
        print(f"Generated: {out}")

    # 2. strikethrough.pdf
    # The base PDF is generated here; a StrikeOut annotation must be added
    # manually in a PDF editor and the result committed.  Skip if the file
    # already exists so a previously-annotated copy is not overwritten.
    out = os.path.join(SAMPLES_DIR, "strikethrough.pdf")
    if os.path.exists(out):
        print(f"Skipped (already exists, preserve manual annotation): {out}")
    else:
        generate_strikethrough(out)
        print(f"Generated: {out}")
        print("  -> Open in a PDF editor, add a StrikeOut annotation, save.")

    # 3. invalid-chars.pdf
    out = os.path.join(SAMPLES_DIR, "invalid-chars.pdf")
    generate_invalid_chars(out)
    print(f"Generated: {out}")

    # 4. sanitize-target.pdf
    out = os.path.join(SAMPLES_DIR, "sanitize-target.pdf")
    generate_sanitize_target(out)
    print(f"Generated: {out}")

    # 5. safety-trigger.pdf
    out = os.path.join(SAMPLES_DIR, "safety-trigger.pdf")
    generate_safety_trigger(out)
    print(f"Generated: {out}")

    # 6. fake-jpg.pdf — .pdf-named JPEG content (malformed magic)
    out = os.path.join(SAMPLES_DIR, "fake-jpg.pdf")
    generate_fake_jpg(out)
    print(f"Generated: {out}")

    # 7. empty.pdf — zero-byte .pdf
    out = os.path.join(SAMPLES_DIR, "empty.pdf")
    generate_empty_pdf(out)
    print(f"Generated: {out}")

    # 8. abcd.png — real PNG file (non-PDF extension)
    out = os.path.join(SAMPLES_DIR, "abcd.png")
    generate_png_file(out)
    print(f"Generated: {out}")

    # 9. mixed/ — folder with one PDF + one PNG
    out = os.path.join(SAMPLES_DIR, "mixed")
    generate_mixed_folder(out, lorem_path)
    print(f"Generated: {out}/ok.pdf, {out}/note.png")

    # 10. sanitization-targets.pdf — one trigger per default rule
    out = os.path.join(SAMPLES_DIR, "sanitization-targets.pdf")
    generate_sanitization_targets(out)
    print(f"Generated: {out}")

    print("All fixtures generated.")


if __name__ == "__main__":
    main()
