from pathlib import Path
import sys,hashlib
from unittest.mock import Mock,patch
sys.path.insert(0,"clinical-crf-to-cdisc")
from crf.import_word.importer import import_word
p=Path("evidence/04/samples/sample_crf.doc")
data=p.read_bytes()
cuts=sorted(set(range(0,len(data),512))|{1,8,511,len(data)-1})
trap=Mock()
with patch("crf.import_word.importer.discover_converter",return_value=None):
 for n in cuts:
  for c in (None,trap):
   r=import_word(data[:n],"renamed.docx","Audit",converter=c)
   assert r.error_category=="CORRUPT_FILE" and r.registry is None,(n,r.error_category)
   assert r.original_sha256==hashlib.sha256(data[:n]).hexdigest()
 assert import_word(data,"valid.doc","Audit").error_category=="MISSING_CONVERTER"
assert not trap.mock_calls and data==p.read_bytes()
print(len(cuts),"cuts x 2 passed, converter calls 0, hashes unchanged, valid control MISSING_CONVERTER")
