"""Read small trusted local documents. No network, macro execution, formula evaluation."""
import sys, json, zipfile, re, posixpath
from pathlib import Path
from xml.etree import ElementTree as ET
from html.parser import HTMLParser

path, fmt, max_input, max_output, max_rows = sys.argv[1:]
max_input, max_output, max_rows = map(int, (max_input,max_output,max_rows))
if Path(path).stat().st_size > max_input:
    raise ValueError("DOCUMENT_INPUT_LIMIT")
W="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
P="{http://schemas.openxmlformats.org/package/2006/relationships}"
sections=[]
def xml(z,name):
    info=z.getinfo(name)
    if info.file_size>max_input: raise ValueError("DOCUMENT_XML_LIMIT")
    with z.open(info) as f: data=f.read(max_input+1)
    if len(data)>max_input: raise ValueError("DOCUMENT_XML_LIMIT")
    text=data.decode("utf-8-sig")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)",text,re.I): raise ValueError("DOCUMENT_XML")
    return ET.fromstring(text)
def texts(node,tag):
    return "".join(t.text or "" for t in node.iter(tag))
def push(name,text,rows=None):
    if len(sections)>=128: raise ValueError("DOCUMENT_SECTION_LIMIT")
    row={"name":name,"text":text}
    if rows is not None: row["rows"]=rows
    sections.append(row)
    if len(json.dumps(sections,ensure_ascii=False).encode())>max_output: raise ValueError("DOCUMENT_OUTPUT_LIMIT")
class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.skip=0;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
        if not self.skip and tag in ("p","div","br","li","h1","h2","h3","tr"):self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style") and self.skip:self.skip-=1
        if not self.skip and tag in ("p","div","li","h1","h2","h3","tr"):self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)
if fmt=="html":
    with open(path,"rb") as f: data=f.read(max_input+1)
    if len(data)>max_input:raise ValueError("DOCUMENT_LIMIT")
    parser=VisibleHTML();parser.feed(data.decode("utf-8-sig"));parser.close()
    push("html","\n".join(x.strip() for x in "".join(parser.parts).splitlines() if x.strip()))
elif fmt in ("docx","xlsx"):
    with zipfile.ZipFile(path) as z:
        entries=z.infolist()
        if len(entries)>2048 or len({i.filename for i in entries})!=len(entries) or sum(i.file_size for i in entries)>max_input*8:raise ValueError("DOCUMENT_ZIP_LIMIT")
        if fmt=="docx":
            root=xml(z,"word/document.xml")
            paragraphs=[texts(p,W+"t") for p in root.iter(W+"p")]
            if len(paragraphs)>max_rows:raise ValueError("DOCUMENT_ROW_LIMIT")
            push("document","\n".join(paragraphs))
        else:
            book=xml(z,"xl/workbook.xml");rels=xml(z,"xl/_rels/workbook.xml.rels")
            by_id={v.attrib["Id"]:v.attrib["Target"] for v in rels.findall(P+"Relationship") if v.attrib.get("TargetMode")!="External"}
            shared=[]
            if "xl/sharedStrings.xml" in z.namelist():shared=[texts(n,S+"t") for n in xml(z,"xl/sharedStrings.xml").findall(S+"si")]
            total=0; retained=0
            for sheet in book.iter(S+"sheet"):
                target=by_id[sheet.attrib[R+"id"]]
                name=posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/"+target)
                if not name.startswith("xl/worksheets/"):raise ValueError("DOCUMENT_SHEET")
                rows=[]
                for row in xml(z,name).iter(S+"row"):
                    total+=1
                    if total>max_rows:raise ValueError("DOCUMENT_ROW_LIMIT")
                    values=[]
                    for c in row.findall(S+"c"):
                        ref=c.attrib.get("r","");m=re.fullmatch(r"([A-Z]+)[1-9][0-9]*",ref)
                        if not m:raise ValueError("DOCUMENT_CELL")
                        col=0
                        for char in m.group(1):col=col*26+ord(char)-64
                        if col>256 or col<=len(values):raise ValueError("DOCUMENT_COLUMN_LIMIT")
                        values.extend([""]*(col-1-len(values)))
                        v=c.findtext(S+"v") or ""
                        t=c.attrib.get("t")
                        if t=="s":
                            idx=int(v)
                            if idx<0 or idx>=len(shared):raise ValueError("DOCUMENT_SHARED_STRING")
                            v=shared[idx]
                        elif t=="inlineStr":v=texts(c,S+"t")
                        values.append(v)
                    retained+=len(json.dumps(values,ensure_ascii=False).encode())
                    if retained>max_output:raise ValueError("DOCUMENT_OUTPUT_LIMIT")
                    rows.append(values)
                push(sheet.attrib["name"],"\n".join("\t".join(v) for v in rows),rows)
elif fmt=="pdf":
    # Optional pypdf installation; no OCR or layout reconstruction.
    from pypdf import PdfReader
    reader=PdfReader(path)
    if len(reader.pages)>min(max_rows,128):raise ValueError("DOCUMENT_PAGE_LIMIT")
    for i,page in enumerate(reader.pages):push(str(i+1),page.extract_text() or "")
else:raise ValueError("DOCUMENT_FORMAT")
encoded=json.dumps({"format":fmt,"sections":sections},ensure_ascii=False).encode("utf-8")
if len(encoded)>max_output:raise ValueError("DOCUMENT_OUTPUT_LIMIT")
sys.stdout.buffer.write(encoded)
