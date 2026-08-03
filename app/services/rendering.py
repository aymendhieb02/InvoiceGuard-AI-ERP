from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium


class DocumentRenderError(ValueError):
    pass


@dataclass(frozen=True)
class VisionInput:
    data: bytes
    media_type: str


class DocumentRenderer:
    def __init__(self, *, max_pdf_pages: int = 8, pdf_render_scale: float = 2.0) -> None:
        if max_pdf_pages <= 0 or pdf_render_scale <= 0:
            raise ValueError("PDF rendering limits must be positive.")
        self.max_pdf_pages = max_pdf_pages
        self.pdf_render_scale = pdf_render_scale

    def render(self, file_bytes: bytes, media_type: str) -> list[VisionInput]:
        if not file_bytes:
            raise DocumentRenderError("Cannot render an empty document.")
        if media_type != "application/pdf":
            return [VisionInput(data=file_bytes, media_type=media_type)]

        try:
            document = pdfium.PdfDocument(file_bytes)
        except Exception as exc:
            raise DocumentRenderError("The uploaded PDF cannot be opened.") from exc
        try:
            page_count = len(document)
            if page_count == 0:
                raise DocumentRenderError("The uploaded PDF has no pages.")
            if page_count > self.max_pdf_pages:
                raise DocumentRenderError(
                    f"PDF has {page_count} pages; the configured limit is {self.max_pdf_pages}."
                )
            pages: list[VisionInput] = []
            for page_index in range(page_count):
                page = document[page_index]
                bitmap = page.render(scale=self.pdf_render_scale)
                image = bitmap.to_pil()
                output = BytesIO()
                image.save(output, format="PNG", optimize=True)
                pages.append(VisionInput(output.getvalue(), "image/png"))
                bitmap.close()
                page.close()
            return pages
        except DocumentRenderError:
            raise
        except Exception as exc:
            raise DocumentRenderError("PDF rendering failed.") from exc
        finally:
            document.close()

