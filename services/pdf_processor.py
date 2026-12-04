from io import BytesIO
from pypdf import PdfReader

def extract_pdf(data):
    reader=PdfReader(BytesIO(data))
    if reader.is_encrypted:
        try: reader.decrypt("")
        except Exception as exc: raise ValueError("This PDF is password protected.") from exc
    pages=[]
    for i,page in enumerate(reader.pages,1):
        text=(page.extract_text() or "").strip()
        if text: pages.append((i,text))
    if not pages: raise ValueError("No selectable text was found. Scanned PDFs need OCR and are not supported yet.")
    return pages

def chunks(pages, size=1100, overlap=150):
    out=[]
    for page,text in pages:
        start=0
        while start<len(text):
            out.append((page,text[start:start+size]))
            start+=size-overlap
    return out
