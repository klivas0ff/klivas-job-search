"""Сборка CV в HTML (превью = PDF) и в простой текст (то, что видит ATS).

Три шаблона, все без засечек, все в одну колонку, без фото, без таблиц и графики.
Различаются композицией шапки, оформлением секций и акцентом.
Cover letter — отдельный деловой шаблон, не копия CV.
"""
import html
import os
import re

from . import dates, skills_out

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

THEMES = {
    'editorial': {'name': 'Editorial', 'desc': 'Дефолт. Крупное имя, секции с линией слева, больше воздуха.'},
    'modern': {'name': 'Modern', 'desc': 'Акцентная линия под заголовками секций, разрядка.'},
    'centered': {'name': 'Centered', 'desc': 'Шапка по центру.'},
}
LEGACY = {'t1': 'modern', 't2': 'modern', 't3': 'modern', 't4': 'editorial', 't5': 'centered'}
SANS = "'Helvetica Neue', Helvetica, Arial, 'Segoe UI', sans-serif"

BASE_CSS = """
@page { size: A4; margin: 14mm 15mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #f3f4f6; }
body { font-family: %s; font-size: var(--fs-body); line-height: var(--lh);
       color: #16181d; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { width: 210mm; min-height: 297mm; margin: 12px auto; padding: 14mm 15mm;
        background: #fff; box-shadow: 0 1px 6px rgba(0,0,0,.18); }
h1, h2, h3 { margin: 0; font-weight: 600; }
h1 { font-size: var(--fs-name); letter-spacing: var(--ls-name); font-weight: var(--fw-name); }
.role { font-size: var(--fs-role); color: var(--accent); margin: 3px 0 0; font-weight: 600; }
.tagline { font-size: var(--fs-small); color: #4b5563; margin: 3px 0 0; }
.contacts { margin: var(--gap-head) 0 0; font-size: var(--fs-small); color: #33383f; }
.contacts span + span::before { content: '  |  '; color: #9aa1ad; }
section { margin-top: var(--gap-sec); }
h2 { font-size: var(--fs-h2); color: var(--h2-color); text-transform: uppercase;
     letter-spacing: var(--ls-h2); border-bottom: var(--h2-border); padding-bottom: var(--h2-pad);
     margin-bottom: var(--gap-h2); font-weight: 700; }
p { margin: 0 0 6px; }
.job { margin-bottom: var(--gap-job); break-inside: avoid; page-break-inside: avoid; }
.job-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
.job-title { font-size: var(--fs-job); font-weight: 700; }
.job-company { font-size: var(--fs-job); font-weight: 600; color: var(--accent); }
.job-meta { font-size: var(--fs-small); color: #5b6270; white-space: nowrap; }
.job ul { margin: 2px 0 0; padding-left: 16px; }
.job li { margin: 2px 0; }
.job-label { margin: 6px 0 0; font-size: var(--fs-small); font-weight: 700;
  letter-spacing: .04em; text-transform: uppercase; color: #334155; }
.skill-row { margin: 2px 0; }
.skill-group { font-weight: 700; }
.skills-out { margin-top: 2px; }
.skills-out .skill-group-title { font-weight: 700; margin: 9px 0 4px; font-size: var(--fs-small);
  letter-spacing: .08em; text-transform: uppercase; color: #334155; text-align: center; }
.skills-out .skills-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 2px 16px; }
.skills-out .skill-item { font-size: var(--fs-body); line-height: 1.35; }
.skills-out .skill-years { font-weight: 700; color: #16181d; }
.edu-row { margin: 3px 0; display: flex; justify-content: space-between; gap: 10px; }
.muted { color: #5b6270; }
@media print { html, body { background: #fff; }
  .page { width: auto; min-height: 0; margin: 0; padding: 0; box-shadow: none; } }
""" % SANS

THEME_CSS = {
    'modern': """:root { --fs-body: 10pt; --lh: 1.42; --fs-name: 23pt; --fw-name: 700; --ls-name: -.01em;
  --fs-role: 11pt; --fs-small: 8.8pt; --fs-h2: 9.5pt; --fs-job: 10.5pt; --accent: #0f766e;
  --h2-color: #0f766e; --ls-h2: .14em; --h2-border: 2px solid #0f766e; --h2-pad: 4px;
  --gap-sec: 14px; --gap-h2: 8px; --gap-job: 11px; --gap-head: 9px; }""",
    'editorial': """:root { --fs-body: 10.2pt; --lh: 1.5; --fs-name: 27pt; --fw-name: 300; --ls-name: -.015em;
  --fs-role: 11.5pt; --fs-small: 9pt; --fs-h2: 9.5pt; --fs-job: 10.6pt; --accent: #1e3a8a;
  --h2-color: #1e3a8a; --ls-h2: .12em; --h2-border: none; --h2-pad: 0;
  --gap-sec: 17px; --gap-h2: 8px; --gap-job: 13px; --gap-head: 11px; }
  section { padding-left: 13px; border-left: 2px solid #e3e6ec; }
  header { padding-left: 13px; border-left: 2px solid #1e3a8a; }""",
    'centered': """:root { --fs-body: 10pt; --lh: 1.45; --fs-name: 22pt; --fw-name: 600; --ls-name: .02em;
  --fs-role: 10.5pt; --fs-small: 8.8pt; --fs-h2: 9pt; --fs-job: 10.4pt; --accent: #334155;
  --h2-color: #0f172a; --ls-h2: .16em; --h2-border: 1px solid #d6dae1; --h2-pad: 4px;
  --gap-sec: 15px; --gap-h2: 9px; --gap-job: 12px; --gap-head: 10px; }
  header { text-align: center; padding-bottom: 12px; border-bottom: 1px solid #d6dae1; }
  header .role { color: #0f172a; } h2 { text-align: center; border-top: 1px solid #d6dae1;
  border-bottom: none; padding: 5px 0 0; }""",
}


HEADER_TAGLINE = False


def theme_id(value):
    value = value or 'editorial'
    return value if value in THEMES else LEGACY.get(value, 'editorial')


def _esc(v):
    return html.escape(str(v or ''))


def job_blocks(job):
    blocks = []
    for bullet in job.get('bullets') or []:
        text = (bullet.get('text') or '').strip()
        if not text:
            continue
        section = bullet.get('section') or ''
        if blocks and blocks[-1][0] == section:
            blocks[-1][1].append(text)
        else:
            blocks.append([section, [text]])
    return blocks


def _section_label(section):
    return {'impact': 'Impact', 'scope': 'Scope'}.get(section, '')


def company_with_domains(job):
    name = (job.get('company') or '').strip()
    domains = [d.strip() for d in (job.get('domains') or []) if (d or '').strip()]
    if not domains:
        return name
    return '%s (%s)' % (name, ', '.join(domains))


def _summary(profile, summary_key=None):
    if summary_key and summary_key in profile.get('summary_variants', {}):
        text = profile['summary_variants'][summary_key]
    else:
        text = profile.get('summary', '') or ''
    if '{years}' in text:
        text = text.replace('{years}', str(dates.total_years(profile.get('experience') or [])))
    return text


def _skills_html(profile, out_skills):
    if out_skills:
        groups = skills_out.build_groups(skills_out.with_base_skill_companies(profile))
        if not groups:
            return ''
        chunks = ['<section><h2>Skills</h2><div class="skills-out">']
        for group in groups:
            chunks.append('<div class="skill-group-title">%s</div><div class="skills-grid">' % _esc(group['group']))
            for item in group['items']:
                years = item.get('years') or ''
                if years:
                    chunks.append('<div class="skill-item">%s <span class="skill-years">(%s)</span></div>'
                                  % (_esc(item['label']), _esc(years)))
                else:
                    chunks.append('<div class="skill-item">%s</div>' % _esc(item['label']))
            chunks.append('</div>')
        chunks.append('</div></section>')
        return ''.join(chunks)
    if not profile.get('skills'):
        return ''
    chunks = ['<section><h2>Skills</h2>']
    for group in profile['skills']:
        if not group.get('items'):
            continue
        chunks.append('<div class="skill-row"><span class="skill-group">%s:</span> %s</div>'
                      % (_esc(group['group']), _esc(', '.join(group['items']))))
    chunks.append('</section>')
    return ''.join(chunks)


def build_html(profile, theme='editorial', summary_key=None, out_skills=False):
    theme = theme_id(theme)
    css = BASE_CSS + THEME_CSS[theme]
    out = ['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
           '<title>%s - %s</title>' % (_esc(profile['name']), _esc(profile['title'])),
           '<style>%s</style></head><body><article class="page">' % css]

    out.append('<header><h1>%s</h1><p class="role">%s</p>' % (_esc(profile['name']), _esc(profile['title'])))
    if HEADER_TAGLINE and profile.get('tagline'):
        out.append('<p class="tagline">%s</p>' % _esc(profile['tagline']))
    bits = [profile.get(k) for k in ('location', 'phone', 'email', 'linkedin') if profile.get(k)]
    out.append('<div class="contacts">%s</div></header>'
               % ''.join('<span>%s</span>' % _esc(b) for b in bits))

    summary = _summary(profile, summary_key)
    if summary:
        out.append('<section><h2>Summary</h2><p>%s</p></section>' % _esc(summary))

    skills_block = _skills_html(profile, out_skills)
    if skills_block and not out_skills:
        out.append(skills_block)

    if profile.get('experience'):
        out.append('<section><h2>Experience</h2>')
        for job in profile['experience']:
            out.append('<div class="job"><div class="job-head"><div>'
                       '<span class="job-title">%s</span>, <span class="job-company">%s</span></div>'
                       '<div class="job-meta">%s - %s</div></div>'
                       % (_esc(job['title']), _esc(company_with_domains(job)), _esc(job['start']),
                          _esc(job['end'] + (' \u00b7 ' + dates.job_duration(job)
                               if profile.get('show_durations', True) and dates.job_duration(job) else ''))))
            if job.get('location'):
                out.append('<div class="job-meta muted">%s</div>' % _esc(job['location']))
            for section, texts in job_blocks(job):
                label = _section_label(section)
                if label:
                    out.append('<div class="job-label">%s</div>' % label)
                out.append('<ul>' + ''.join('<li>%s</li>' % _esc(text) for text in texts) + '</ul>')
            if job.get('stack') and not out_skills:
                out.append('<div class="skill-row" style="margin-top:3px"><span class="skill-group">Tech stack &amp; skills:</span> %s</div>'
                           % _esc(', '.join(job['stack'])))
            out.append('</div>')
        out.append('</section>')

    if skills_block and out_skills:
        out.append(skills_block)

    if profile.get('education'):
        out.append('<section><h2>Education</h2>')
        for e in profile['education']:
            out.append('<div class="edu-row"><div><strong>%s</strong> - %s</div><div class="job-meta">%s</div></div>'
                       % (_esc(e['school']), _esc(e['degree']), _esc(e.get('years', ''))))
        out.append('</section>')

    if profile.get('certifications'):
        out.append('<section><h2>Certifications</h2><p>%s</p></section>' % _esc('; '.join(profile['certifications'])))
    if profile.get('languages'):
        out.append('<section><h2>Languages</h2><p>%s</p></section>' % _esc('; '.join(profile['languages'])))
    if profile.get('additional'):
        out.append('<section><h2>Additional Information</h2>')
        for item in profile['additional']:
            out.append('<div class="skill-row">%s</div>' % _esc(item['text'].rstrip('.') + '.'))
        out.append('</section>')

    out.append('</article></body></html>')
    return ''.join(out)


def plain_text(profile, summary_key=None, out_skills=False):
    rows = [profile['name'], profile['title'],
            profile.get('tagline', '') if HEADER_TAGLINE else '',
            profile.get('email', ''), profile.get('phone', ''), profile.get('location', ''),
            profile.get('linkedin', ''), '', 'Summary', _summary(profile, summary_key), '', 'Skills']
    if out_skills:
        for group in skills_out.build_groups(skills_out.with_base_skill_companies(profile)):
            rows.append(group['group'] + ': ' + ', '.join(skills_out.line(item) for item in group['items']))
    else:
        for group in profile.get('skills', []):
            if group.get('items'):
                rows.append('%s: %s' % (group['group'], ', '.join(group['items'])))
    rows += ['', 'Experience']
    for job in profile.get('experience', []):
        rows.append('%s, %s | %s - %s (%s) | %s' % (job['title'], company_with_domains(job), job['start'],
                                                     job['end'], dates.job_duration(job), job.get('location', '')))
        for section, texts in job_blocks(job):
            label = _section_label(section)
            if label:
                rows.append(label)
            rows.extend('- ' + text for text in texts)
        if job.get('stack') and not out_skills:
            rows.append('Tech stack & skills: ' + ', '.join(job['stack']))
    rows += ['', 'Education']
    for e in profile.get('education', []):
        rows.append('%s - %s (%s)' % (e['school'], e['degree'], e.get('years', '')))
    rows += ['', 'Certifications', '; '.join(profile.get('certifications', [])),
             '', 'Languages', '; '.join(profile.get('languages', []))]
    if profile.get('additional'):
        rows += ['', 'Additional Information'] + [i['text'] for i in profile['additional']]
    return '\n'.join(r for r in rows if r is not None)


LETTER_FONT = "'Inter', Arial, 'Helvetica Neue', Helvetica, sans-serif"
LETTER_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500&display=swap');
@page { size: A4; margin: 25.4mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #f3f4f6; }
body { font-family: %s; font-size: 11pt; line-height: 1.45; color: #20242B;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.page { width: 210mm; min-height: 297mm; margin: 12px auto; padding: 25.4mm;
        background: #fff; }
.letter-body p { margin: 0 0 11pt; font-size: 11pt; font-weight: 400; line-height: 1.45; color: #20242B; }
.letter-body p.greet { margin: 0 0 12pt; }
.letter-body p:last-child { margin-bottom: 0; }
.letter-sign { margin: 14pt 0 0; }
.letter-sign .close { margin: 0; }
.letter-sign .who { margin: 2pt 0 0; font-size: 11pt; font-weight: 500; color: #20242B; }
.letter-contacts { margin: 8pt 0 0; font-size: 10pt; line-height: 1.35; color: #475569; }
.letter-contacts p { margin: 0; }
.letter-contacts a { color: #475569; text-decoration: none; }
@media print { html, body { background: #fff; }
  .page { width: auto; min-height: 0; margin: 0; padding: 0; } }
""" % LETTER_FONT


def _letter_linkedin_href(url):
    text = (url or "").strip()
    if not text:
        return ""
    if not re.match(r"^https?://", text, re.I):
        return "https://" + text.lstrip("/")
    return text


def _letter_linkedin_label(url):
    href = _letter_linkedin_href(url)
    text = re.sub(r"^https?://(www\.)?", "", href, flags=re.I).rstrip("/")
    return text or "linkedin.com/in/your-profile"


def _strip_trailing_contacts(profile, text):
    drop = set()
    for key in ("email", "phone", "linkedin", "location", "name"):
        value = (profile.get(key) or "").strip().lower()
        if not value:
            continue
        drop.add(value)
        drop.add(re.sub(r"^https?://(www\.)?", "", value, flags=re.I).rstrip("/"))
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    while lines:
        raw = lines[-1].strip()
        low = raw.lower()
        short = re.sub(r"^https?://(www\.)?", "", raw, flags=re.I).rstrip("/").lower()
        if low in drop or short in drop:
            lines.pop()
            while lines and not lines[-1].strip():
                lines.pop()
            continue
        break
    cleaned = "\n".join(lines).strip()
    while "\n\n\n" in cleaned:
        cleaned = cleaned.replace("\n\n\n", "\n\n")
    return cleaned


def _letter_parts(profile, letter_text):
    """greeting, body, close, name — name once in signature; contacts only in PDF block."""
    text = _strip_trailing_contacts(profile, (letter_text or "").strip())
    name = (profile.get("name") or "").strip() or "Your Name"
    close = "Best regards"
    greet = "Dear Hiring Team,"
    close_re = re.compile(
        r"(?is)^(.*?)\n+(best regards|kind regards|sincerely|yours sincerely),?\s*(?:\n+.*)?$"
    )
    match = close_re.match(text)
    mid = match.group(1).strip() if match else text
    greet_re = re.compile(r"(?is)^(dear[^\n]*|hello|hi|good day),?\s*\n+(.*)$")
    gmatch = greet_re.match(mid)
    if gmatch:
        raw = gmatch.group(1).strip()
        if raw.lower().startswith("dear"):
            greet = raw if raw.endswith(",") else raw + ","
        else:
            greet = "Dear Hiring Team,"
        body = gmatch.group(2).strip()
    else:
        body = mid
    if name and re.search(r"(?im)^%s\s*$" % re.escape(name), body):
        body = re.sub(r"(?im)^%s\s*$" % re.escape(name), "", body).strip()
    return greet, body, close, name


def _letter_body_text(profile, letter_text):
    """Plain text for application fields: greeting + body + close + name, no contacts."""
    greet, body, close, name = _letter_parts(profile, letter_text)
    return "\n\n".join([greet, body, close + ",", name]).strip()


def build_cover_letter_html(profile, letter_text, company="", role="", theme=None):
    greet, body, close, name = _letter_parts(profile, letter_text)
    body_html = "".join(
        "<p>%s</p>" % _esc(par.strip()).replace("\n", "<br>")
        for par in body.split("\n\n")
        if par.strip()
    )
    contacts = []
    location = (profile.get("location") or "").strip()
    email = (profile.get("email") or "").strip()
    phone = (profile.get("phone") or "").strip()
    linkedin = (profile.get("linkedin") or "").strip()
    if location:
        contacts.append("<p>%s</p>" % _esc(location))
    if email:
        contacts.append('<p><a href="mailto:%s">%s</a></p>' % (_esc(email), _esc(email)))
    if phone:
        tel = re.sub(r"[^\d+]", "", phone)
        contacts.append('<p><a href="tel:%s">%s</a></p>' % (_esc(tel), _esc(phone)))
    if linkedin:
        href = _esc(_letter_linkedin_href(linkedin))
        label = _esc(_letter_linkedin_label(linkedin))
        contacts.append('<p><a href="%s">%s</a></p>' % (href, label))
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Cover letter</title>"
        "<style>%s</style></head><body><article class=\"page\">"
        '<div class="letter-body"><p class="greet">%s</p>%s</div>'
        '<div class="letter-sign"><p class="close">%s,</p><p class="who">%s</p></div>'
        "%s"
        "</article></body></html>"
        % (
            LETTER_CSS,
            _esc(greet),
            body_html,
            _esc(close),
            _esc(name),
            ('<div class="letter-contacts">%s</div>' % "".join(contacts)) if contacts else "",
        )
    )
