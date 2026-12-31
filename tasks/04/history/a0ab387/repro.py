import sys,io
from unittest.mock import patch
sys.path.insert(0,"clinical-crf-to-cdisc")
from crf.import_word.importer import import_word
from docx import Document
b=io.BytesIO()
doc=Document()
doc.add_paragraph("Height (cm) ___")
doc.save(b)
with patch("crf.import_word.importer.discover_converter",return_value=None):
 for data in (bytes.fromhex("D0CF11E0A1B11AE1"), b"broken",b.getvalue()):
  r=import_word(data,"sample.doc","Review04")
  print(len(data),r.detection.detected,r.status,r.error_category,r.registry is None)
