"""Extract addressable evidence, rank text and normalize images for local inference."""
from collections import Counter
from pathlib import Path
from functools import lru_cache
import base64
import io
import math
import re
import shutil
import subprocess
import tempfile
import zipfile
import fitz
from PIL import Image, ImageOps
from docx import Document
from docx.table import Table

IMAGE_TYPES={'.png','.jpg','.jpeg','.webp'}
DOC_TYPES={'.txt','.md','.pdf','.docx','.doc'}
STOP=set('a an and are as at be by can do does for from how in is it me of on or that the these this to what when where which who with you'.split())

def tokens(s):
    return [w for w in re.findall(r'\w+',s.casefold()) if w not in STOP]

def image_data(path=None,payload=None):
    with Image.open(path or io.BytesIO(payload)) as im:
        if im.width*im.height>30_000_000:
            raise ValueError('Use an image under 30 megapixels.')
        im=ImageOps.exif_transpose(im).convert('RGBA')
        im.thumbnail((1400,1400))
        base=Image.new('RGB',im.size,'white')
        base.paste(im,mask=im.getchannel('A'))
        out=io.BytesIO()
        base.save(out,format='JPEG',quality=88)
        return base64.b64encode(out.getvalue()).decode()

def pdf_image(path,page):
    with fitz.open(path) as pdf:
        if pdf.needs_pass: raise ValueError('Open an unlocked PDF.')
        if not 1<=page<=len(pdf): raise ValueError(f'Choose a page between 1 and {len(pdf)}.')
        pg=pdf[page-1]
        scale=min(2,1400/max(pg.rect.width,pg.rect.height,1))
        return image_data(payload=pg.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).tobytes('png'))

def office_binary():
    from os import environ
    choices=[shutil.which('soffice'),shutil.which('libreoffice')]
    for k in ('ProgramFiles','ProgramFiles(x86)'):
        if environ.get(k):choices.append(str(Path(environ[k])/'LibreOffice/program/soffice.exe'))
    choices.append('/Applications/LibreOffice.app/Contents/MacOS/soffice')
    return next((p for p in choices if p and Path(p).is_file()),None)

def units(path):
    ext=path.suffix.lower()
    if ext=='.pdf':
        with fitz.open(path) as pdf:
            if pdf.needs_pass:raise ValueError('Open an unlocked PDF.')
            if len(pdf)>250:raise ValueError('Split PDFs over 250 pages before attaching.')
            for i,pg in enumerate(pdf,1):yield f'page {i}',pg.get_text(sort=True)
    elif ext=='.docx':
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>64*1024*1024:raise ValueError('Word document exceeds the expanded size limit.')
        doc=Document(path)
        for i,block in enumerate(doc.iter_inner_content(),1):
            if isinstance(block,Table):
                yield f'table {i}','\n'.join(' | '.join(cell.text for cell in row.cells) for row in block.rows)
            else:yield f'block {i}',block.text
    elif ext=='.doc':
        binary=office_binary()
        if not binary:raise ValueError('For legacy .doc, install LibreOffice or save the document as .docx.')
        with tempfile.TemporaryDirectory() as tmp:
            profile=(Path(tmp)/'profile').as_uri()
            run=subprocess.run([binary,'-env:UserInstallation='+profile,'--headless','--convert-to','docx','--outdir',tmp,str(path)],capture_output=True,timeout=60)
            dst=Path(tmp)/(path.stem+'.docx')
            if run.returncode or not dst.exists():raise ValueError('Word conversion failed. Save a fresh .docx copy.')
            yield from units(dst)
    elif ext in {'.txt','.md'}:
        for i,para in enumerate(re.split(r'\n\s*\n',path.read_text(encoding='utf-8-sig')),1):yield f'paragraph {i}',para
    else:raise ValueError('Choose PDF, Word, plain text, Markdown or an image.')

@lru_cache(maxsize=2)
def passage_index(path, identity):
    """Cache two document indexes. File identity invalidates entries after edits."""
    chunks=[]
    for label,text in units(path):
        text=text.strip()
        for start in range(0,len(text),860):
            chunks.append((label,text[start:start+1000]))
            if len(chunks)>1500:raise ValueError('Split this document into smaller sections.')
    bags=[Counter(tokens(t)) for _,t in chunks]
    lengths=[sum(b.values()) for b in bags]
    return chunks,bags,lengths

def evidence(path, query, overview=False):
    st=path.stat()
    chunks,bags,lengths=passage_index(path,(st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns))
    if not chunks:return []
    if overview:
        idx=sorted({round(i*(len(chunks)-1)/max(1,min(5,len(chunks))-1)) for i in range(min(5,len(chunks)))})
    else:
        avg=sum(lengths)/len(bags) or 1
        scores=[0.0]*len(bags)
        for term in set(tokens(query)):
            df=sum(term in b for b in bags)
            idf=math.log(1+(len(bags)-df+.5)/(df+.5))
            for i,b in enumerate(bags):
                f=b[term]
                scores[i]+=idf*f*2.2/(f+1.2*(.25+.75*lengths[i]/avg))
        idx=sorted((i for i,s in enumerate(scores) if s>0),key=lambda i:-scores[i])[:4]
    return [dict(label=chunks[i][0],text=chunks[i][1]) for i in idx]
