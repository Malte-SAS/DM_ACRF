"""Room 04 · DOC 与 DOCX 只读导入。

合成样例与输入输出契约见 SAMPLES.md；证据脚本见 evidence/04/make_evidence.py。
"""

from .converter import (
    CONVERTER_ENV,
    ConversionFailedError,
    Converter,
    ConverterInfo,
    ConverterTimeoutError,
    ConversionOutput,
    LibreOfficeConverter,
    MissingConverterError,
    ScriptedConverter,
    WordComConverter,
    discover_converter,
)
from .detect import (
    FORMAT_CORRUPT,
    FORMAT_DOC,
    FORMAT_DOCX,
    FormatInfo,
    detect_format,
    sha256_bytes,
)
from .importer import (
    ERROR_CONVERTER_TIMEOUT,
    ERROR_CORRUPT_FILE,
    ERROR_MISSING_CONVERTER,
    MANIFEST_SCHEMA,
    STATUS_FAILED,
    STATUS_OK,
    ImportReport,
    compare_reports,
    import_word,
    write_manifest,
)

__all__ = [
    "CONVERTER_ENV",
    "ConversionFailedError",
    "Converter",
    "ConverterInfo",
    "ConverterTimeoutError",
    "ConversionOutput",
    "LibreOfficeConverter",
    "MissingConverterError",
    "ScriptedConverter",
    "WordComConverter",
    "discover_converter",
    "FORMAT_CORRUPT",
    "FORMAT_DOC",
    "FORMAT_DOCX",
    "FormatInfo",
    "detect_format",
    "sha256_bytes",
    "ERROR_CONVERTER_TIMEOUT",
    "ERROR_CORRUPT_FILE",
    "ERROR_MISSING_CONVERTER",
    "MANIFEST_SCHEMA",
    "STATUS_FAILED",
    "STATUS_OK",
    "ImportReport",
    "compare_reports",
    "import_word",
    "write_manifest",
]
