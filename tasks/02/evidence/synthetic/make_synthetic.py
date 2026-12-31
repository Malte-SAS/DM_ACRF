"""生成 Room 02 合成输入 DOCX（仅合成文本，不使用任何真实研究资料）。

用法：在 room2 根目录执行
    .\\.venv\\Scripts\\python.exe tasks\\02\\evidence\\synthetic\\make_synthetic.py
"""
from io import BytesIO
from pathlib import Path

from docx import Document

HERE = Path(__file__).resolve().parent

TARGETS = {
    "合成-缺单位与缺选项.docx": ["体重 ___", "是否用药 □是 □"],
    "合成-冲突A-体重kg.docx": ["体重：___ kg"],
    "合成-冲突B-体重cm.docx": ["体重：___ cm"],
    "合成-冲突C-是否用药单选.docx": ["是否用药：○是 ○否"],
    "合成-冲突D-是否用药多选.docx": ["是否用药：□是 □否"],
    "合成-冲突E-状态A.docx": ["状态：○是 ○否"],
    "合成-冲突F-状态B.docx": ["状态：○是 ○可能"],
}


def build(lines):
    document = Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def main():
    for name, lines in TARGETS.items():
        path = HERE / name
        path.write_bytes(build(lines))
        print(f"written {path.name} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
