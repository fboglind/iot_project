"""Build index.html from manual_source.html.

Each <!--CODE:path--> marker in the source is replaced by the file
code/<path>, HTML-escaped, so the code shown in the manual is always the
same as the code in the code/ folder. Run after changing either:

    python build_manual.py
"""
import html
import pathlib
import re

HERE = pathlib.Path(__file__).parent


def code_block(match):
    path = HERE / "code" / match.group(1)
    text = path.read_text(encoding="utf-8").rstrip("\n")
    return f"<pre><code>{html.escape(text, quote=False)}</code></pre>"


source = (HERE / "manual_source.html").read_text(encoding="utf-8")
output = re.sub(r"<!--CODE:(.+?)-->", code_block, source)
(HERE / "index.html").write_text(output, encoding="utf-8")
print("Wrote", HERE / "index.html")
