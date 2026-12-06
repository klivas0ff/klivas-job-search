"""Генерация .docx без внешних зависимостей (docx = zip с XML).

Намеренно простая разметка: обычные абзацы, без текстбоксов, колонок и таблиц —
такой файл чисто открывается в Google Docs и полностью читается парсерами.
"""
import zipfile
from xml.sax.saxutils import escape

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_OPEN = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>"""
DOC_CLOSE = """<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>
<w:pgMar w:top="850" w:right="900" w:bottom="850" w:left="900"/></w:sectPr></w:body></w:document>"""


def _p(text, size=21, bold=False, color=None, space_before=0, space_after=60, caps=False):
    rpr = ['<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>', '<w:sz w:val="%d"/>' % size]
    if bold:
        rpr.append('<w:b/>')
    if color:
        rpr.append('<w:color w:val="%s"/>' % color)
    if caps:
        rpr.append('<w:caps/>')
    return ('<w:p><w:pPr><w:spacing w:before="%d" w:after="%d"/></w:pPr>'
            '<w:r><w:rPr>%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
            % (space_before, space_after, ''.join(rpr), escape(text or '')))


def build_cv_docx(profile, path, summary_key=None, out_skills=False):
    body = []
    body.append(_p(profile['name'], size=40, bold=True, space_after=20))
    body.append(_p(profile['title'], size=24, bold=True, color='0F766E', space_after=20))
    from . import dates, render
    if render.HEADER_TAGLINE and profile.get('tagline'):
        body.append(_p(profile['tagline'], size=19, color='444444', space_after=60))
    for label, key in (('Email', 'email'), ('Phone', 'phone'), ('Location', 'location'), ('LinkedIn', 'linkedin')):
        if profile.get(key):
            body.append(_p('%s: %s' % (label, profile[key]), size=19, space_after=0))

    def heading(text):
        body.append(_p(text, size=22, bold=True, color='0F766E', space_before=220, space_after=60, caps=True))

    summary = render._summary(profile, summary_key)
    if summary:
        heading('Summary')
        body.append(_p(summary))

    out_skills = bool(out_skills or profile.get('_out_skills'))
    if out_skills:
        from . import skills_out
        groups = skills_out.build_groups(profile)
        if groups:
            heading('Skills')
            for group in groups:
                body.append(_p(group['group'], size=18, bold=True, space_before=80, space_after=20))
                for item in group['items']:
                    body.append(_p('• ' + skills_out.line(item), space_after=10))
    elif profile.get('skills'):
        heading('Skills')
        for group in profile['skills']:
            body.append(_p('%s: %s' % (group['group'], ', '.join(group['items'])), space_after=40))

    if profile.get('experience'):
        heading('Experience')
        for job in profile['experience']:
            body.append(_p('%s, %s' % (job['title'], render.company_with_domains(job)),
                           size=21, bold=True, space_before=140, space_after=0))
            meta = '%s - %s' % (job['start'], job['end'])
            dur = dates.job_duration(job) if profile.get('show_durations', True) else ''
            if dur:
                meta += ' · ' + dur
            if job.get('location'):
                meta += ' | ' + job['location']
            body.append(_p(meta, size=18, color='555555', space_after=40))
            for section, texts in render.job_blocks(job):
                label = render._section_label(section)
                if label:
                    body.append(_p(label, size=18, bold=True, space_before=80, space_after=20))
                for text in texts:
                    body.append(_p('• ' + text, space_after=20))
            if job.get('stack') and not out_skills:
                body.append(_p('Tech stack & skills: ' + ', '.join(job['stack']), space_before=40, space_after=20))

    if profile.get('education'):
        heading('Education')
        for e in profile['education']:
            body.append(_p('%s - %s (%s)' % (e['school'], e['degree'], e.get('years', '')), space_after=30))
    if profile.get('certifications'):
        heading('Certifications')
        body.append(_p('; '.join(profile['certifications'])))
    if profile.get('languages'):
        heading('Languages')
        body.append(_p('; '.join(profile['languages'])))

    _write(path, DOC_OPEN + ''.join(body) + DOC_CLOSE)
    return path


def build_letter_docx(profile, letter_text, path, company='', role=''):
    from core.render import _letter_linkedin_label, _letter_parts

    greet, main, close, name = _letter_parts(profile, letter_text)
    body = [_p(greet, size=22, space_after=24)]
    for par in main.split('\n\n'):
        text = par.strip()
        if text:
            body.append(_p(text, size=22, space_after=22))
    body.append(_p(close + ',', size=22, space_before=8, space_after=4))
    body.append(_p(name, size=22, space_after=16))
    if profile.get('location'):
        body.append(_p(profile['location'], size=20, color='475569', space_after=0))
    if profile.get('email'):
        body.append(_p(profile['email'], size=20, color='475569', space_after=0))
    if profile.get('phone'):
        body.append(_p(profile['phone'], size=20, color='475569', space_after=0))
    if profile.get('linkedin'):
        body.append(_p(_letter_linkedin_label(profile['linkedin']), size=20, color='475569', space_after=0))
    _write(path, DOC_OPEN + ''.join(body) + DOC_CLOSE)
    return path


def _write(path, document_xml):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', CONTENT_TYPES)
        z.writestr('_rels/.rels', RELS)
        z.writestr('word/document.xml', document_xml)
