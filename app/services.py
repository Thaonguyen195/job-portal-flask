import os
import re
import unicodedata
from datetime import datetime

try:
    import pdfplumber
except Exception:
    pdfplumber = None

try:
    import docx2txt
except Exception:
    docx2txt = None

from docx import Document

from . import db
from .models import (
    CandidateProfile,
    CVExtraction,
    JobRecommendation,
    JobPost,
    JobStatus,
    Notification,
    SiteContent,
    Skill,
)

DEFAULT_SKILLS = [
    'Python', 'Flask', 'Django', 'FastAPI', 'Java', 'Spring Boot', 'JavaScript',
    'TypeScript', 'HTML', 'CSS', 'SQL', 'MySQL', 'PostgreSQL', 'React', 'VueJS',
    'NodeJS', 'Git', 'Docker', 'Testing', 'Communication', 'English', 'Linux',
    'REST API', 'Firebase', 'Android', 'Kotlin', 'C#', 'PHP', 'Laravel', 'Figma',
    'SEO', 'Content', 'Sales', 'UI UX'
]

LEVEL_SCORE = {
    'Intern': 1,
    'Fresher': 2,
    'Junior': 3,
    'Middle': 4,
    'Senior': 5,
}

SITE_CONTENT_DEFAULTS = {
    'home.hero_title': ('Tiêu đề trang chủ', 'Tìm việc dễ hơn, đăng tuyển nhanh hơn và theo dõi hồ sơ tập trung.'),
    'home.hero_subtitle': ('Mô tả trang chủ', 'Tạo hồ sơ trực tuyến, theo dõi ứng tuyển và kết nối với doanh nghiệp trên cùng một website.'),
    'home.about_candidate': ('Giới thiệu ứng viên', 'Hoàn thiện hồ sơ cá nhân, quản lý CV, lưu tin quan tâm và theo dõi trạng thái ứng tuyển.'),
    'home.about_employer': ('Giới thiệu nhà tuyển dụng', 'Đăng tin tuyển dụng, nhận hồ sơ ứng viên và theo dõi hiệu quả tuyển dụng theo từng vị trí.'),
    'home.about_admin': ('Giới thiệu quản trị', 'Quản lý tài khoản, doanh nghiệp, tin tuyển dụng, danh mục, kỹ năng và nội dung hiển thị của website.'),
}


def ensure_site_content():
    created = False
    for key, data in SITE_CONTENT_DEFAULTS.items():
        item = SiteContent.query.filter_by(key=key).first()
        if not item:
            title, value = data
            db.session.add(SiteContent(key=key, title=title, value=value))
            created = True
    if created:
        db.session.commit()


def get_site_content():
    ensure_site_content()
    return {item.key: item.value for item in SiteContent.query.order_by(SiteContent.key.asc()).all()}


def notify_user(user, title, message, link=None):
    db.session.add(Notification(user_id=user.id, title=title, message=message, link=link))


def normalize_text(value):
    value = value or ''
    value = unicodedata.normalize('NFD', value)
    value = ''.join(ch for ch in value if unicodedata.category(ch) != 'Mn')
    value = value.lower()
    return re.sub(r'[^a-z0-9\s\+\#\.]', ' ', value)


def tokenize(value):
    return [token for token in normalize_text(value).split() if len(token) > 1]


def read_text_from_cv(file_path):
    if not os.path.exists(file_path):
        return ''

    ext = file_path.rsplit('.', 1)[-1].lower()

    if ext == 'pdf':
        if not pdfplumber:
            return ''
        try:
            text_parts = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text() or ''
                    if page_text.strip():
                        text_parts.append(page_text)
            return '\n'.join(text_parts).strip()
        except Exception:
            return ''

    if ext in {'docx', 'doc'}:
        if docx2txt:
            try:
                return (docx2txt.process(file_path) or '').strip()
            except Exception:
                pass
        if ext == 'docx':
            try:
                doc = Document(file_path)
                return '\n'.join(p.text for p in doc.paragraphs if p.text.strip())
            except Exception:
                return ''

    return ''


def _looks_like_name(line):
    cleaned = re.sub(r'\s+', ' ', (line or '')).strip(' -–•|:;,.')
    if not cleaned or '@' in cleaned or any(ch.isdigit() for ch in cleaned):
        return False

    normalized = normalize_text(cleaned)
    blocked_words = {
        'fresher', 'junior', 'senior', 'intern', 'backend', 'frontend', 'fullstack',
        'developer', 'engineer', 'spring', 'boot', 'react', 'java', 'python', 'php',
        'objective', 'muc', 'tieu', 'nghe', 'nghiep', 'thong', 'tin', 'ca', 'nhan',
        'hoc', 'van', 'ky', 'nang', 'du', 'an', 'project', 'projects', 'experience',
        'education', 'skills', 'github', 'linkedin'
    }
    if any(token in blocked_words for token in normalized.split()):
        return False

    words = cleaned.split()
    if not (2 <= len(words) <= 5):
        return False

    upper_count = sum(1 for w in words if w[:1].isupper())
    return upper_count >= max(2, len(words) - 1)


def _guess_full_name(text, fallback=''):
    lines = [re.sub(r'\s+', ' ', line).strip() for line in (text or '').splitlines() if line.strip()]
    section_pattern = re.compile(
        r'\b(?:MỤC TIÊU NGHỀ NGHIỆP|THÔNG TIN CÁ NHÂN|HỌC VẤN|KỸ NĂNG(?: MỀM| CHUYÊN MÔN)?|DỰ ÁN TIÊU BIỂU|CHỨNG CHỈ|SỞ THÍCH|DANH HIỆU VÀ GIẢI THƯỞNG)\b',
        flags=re.IGNORECASE,
    )

    candidates = []
    for line in lines[:12]:
        trimmed = section_pattern.split(line)[0].strip()
        trimmed = re.split(r'\s{2,}|[|•·]', trimmed)[0].strip()
        if _looks_like_name(trimmed):
            candidates.append(trimmed)
            continue

        words = trimmed.split()
        if len(words) > 5:
            for size in range(5, 1, -1):
                head = ' '.join(words[:size]).strip()
                if _looks_like_name(head):
                    candidates.append(head)
                    break

    return candidates[0] if candidates else fallback


def _extract_section(text, keywords):
    if not text:
        return ''

    lines = [line.rstrip() for line in text.splitlines()]
    lowered = [normalize_text(line) for line in lines]
    indexes = []
    for idx, line in enumerate(lowered):
        if any(keyword in line for keyword in keywords):
            indexes.append(idx)
    if not indexes:
        return ''

    start = indexes[0] + 1
    collected = []
    for idx in range(start, len(lines)):
        current = lines[idx].strip()
        if not current:
            if collected:
                break
            continue
        current_lower = lowered[idx]
        if idx != start and any(head in current_lower for head in [
            'kinh nghiem', 'experience', 'hoc van', 'education', 'ky nang', 'skills',
            'muc tieu', 'objective', 'du an', 'projects'
        ]):
            break
        collected.append(current)
        if len(collected) >= 12:
            break
    return '\n'.join(collected).strip()


def _normalize_skill_names(text):
    items = []
    for part in re.split(r'[\n,;/\|]+', text or ''):
        name = part.strip()
        if name:
            items.append(name)
    return sorted(dict.fromkeys(items))


def extract_cv_info(cv, upload_root):
    full_path = os.path.join(upload_root, cv.file_path)
    raw_text = read_text_from_cv(full_path)
    text = '\n'.join([
        cv.title or '',
        cv.skills or '',
        cv.experience_summary or '',
        cv.education_summary or '',
        raw_text or '',
    ]).strip()

    email_match = re.search(r'[\w\.-]+@[\w\.-]+', text)
    phone_match = re.search(r'(?:\+84|0)[0-9\s\.]{8,12}', text)
    found_skills = []
    lower_text = normalize_text(text)
    for skill in DEFAULT_SKILLS:
        if normalize_text(skill) in lower_text:
            found_skills.append(skill)
    if cv.skills:
        found_skills.extend(_normalize_skill_names(cv.skills))

    extraction = cv.extraction or CVExtraction(cv=cv)
    db.session.add(extraction)
    extraction.extracted_name = _guess_full_name(raw_text, cv.candidate.user.full_name)
    extraction.extracted_email = email_match.group(0) if email_match else cv.candidate.user.email
    extraction.extracted_phone = phone_match.group(0).replace(' ', '').replace('.', '') if phone_match else cv.candidate.user.phone
    extraction.extracted_skills = ', '.join(sorted(dict.fromkeys(found_skills)))
    extraction.extracted_education = _extract_section(text, ['hoc van', 'education']) or (cv.education_summary or '')
    extraction.extracted_experience = _extract_section(text, ['kinh nghiem', 'experience']) or (cv.experience_summary or '')
    extraction.extracted_objective = _extract_section(text, ['muc tieu nghe nghiep', 'muc tieu', 'objective'])
    extraction.raw_text = raw_text
    extraction.processed_at = datetime.utcnow()
    db.session.commit()
    return extraction


def parse_candidate_skills(candidate, cv=None):
    skill_names = {skill.name.strip() for skill in candidate.skills if skill.name}
    if cv and cv.skills:
        skill_names.update({item.strip() for item in cv.skills.split(',') if item.strip()})
    if cv and cv.extraction and cv.extraction.extracted_skills:
        skill_names.update({item.strip() for item in cv.extraction.extracted_skills.split(',') if item.strip()})
    return sorted(skill_names)


def parse_job_keywords(job):
    text = ' '.join([job.title or '', job.description or '', job.requirement or '', job.category.name if job.category else ''])
    normalized = normalize_text(text)
    found = set()
    for skill in DEFAULT_SKILLS:
        if normalize_text(skill) in normalized:
            found.add(skill)
    return sorted(found)


def extract_years_of_experience(text):
    text = normalize_text(text)
    matches = re.findall(r'(\d+)\s*(?:nam|year)', text)
    if matches:
        return max(int(item) for item in matches)
    if 'senior' in text:
        return 4
    if 'middle' in text:
        return 3
    if 'junior' in text:
        return 1
    if 'fresher' in text or 'intern' in text or 'thuc tap' in text:
        return 0
    return 0


def get_candidate_level(candidate):
    years = extract_years_of_experience(candidate.experience or '')
    if years >= 4:
        return 'Senior'
    if years >= 2:
        return 'Middle'
    if years >= 1:
        return 'Junior'
    text = normalize_text(candidate.experience or '')
    if 'intern' in text or 'thuc tap' in text:
        return 'Intern'
    return 'Fresher'


def build_ai_recommendation(candidate, job, cv=None):
    candidate_skills = parse_candidate_skills(candidate, cv)
    candidate_skill_norm = {normalize_text(item): item for item in candidate_skills}
    job_skills = parse_job_keywords(job)
    job_skill_norm = {normalize_text(item): item for item in job_skills}
    matched_norm = sorted(set(candidate_skill_norm).intersection(job_skill_norm))
    matched_skills = [candidate_skill_norm[item] for item in matched_norm]

    if job_skill_norm:
        skill_score = round(len(matched_norm) / len(job_skill_norm) * 45, 2)
    else:
        job_text = normalize_text(f"{job.title} {job.requirement} {job.description}")
        loose_hits = sum(1 for key in candidate_skill_norm if key and key in job_text)
        skill_score = min(loose_hits * 9, 45)

    desired_position = candidate.desired_position or ''
    desired_tokens = set(tokenize(desired_position))
    job_title_tokens = set(tokenize(job.title))
    title_score = 0
    if desired_tokens:
        overlap = len(desired_tokens.intersection(job_title_tokens)) / max(len(desired_tokens), 1)
        title_score = round(overlap * 15, 2)

    candidate_location = normalize_text(candidate.preferred_location or candidate.address or '')
    job_location = normalize_text(job.location)
    location_score = 0
    if candidate_location and job_location:
        if candidate_location in job_location or job_location in candidate_location:
            location_score = 10
        elif any(token in job_location for token in candidate_location.split() if len(token) > 2):
            location_score = 6

    salary_score = 0
    expected_salary = candidate.expected_salary_min or 0
    if expected_salary and job.salary_max:
        if job.salary_max >= expected_salary:
            salary_score = 10
        elif job.salary_min and job.salary_min >= expected_salary * 0.8:
            salary_score = 5
    elif expected_salary == 0:
        salary_score = 4

    candidate_level = get_candidate_level(candidate)
    job_level = job.experience_level or ''
    candidate_level_score = LEVEL_SCORE.get(candidate_level, 2)
    job_level_score = LEVEL_SCORE.get(job_level, 2)
    diff = abs(candidate_level_score - job_level_score)
    if diff == 0:
        experience_score = 10
    elif diff == 1:
        experience_score = 7
    elif diff == 2:
        experience_score = 3
    else:
        experience_score = 0

    job_type_score = 0
    preferred_job_type = normalize_text(candidate.preferred_job_type or '')
    if preferred_job_type:
        if preferred_job_type == normalize_text(job.job_type):
            job_type_score = 10
    else:
        job_type_score = 4

    total = round(min(skill_score + title_score + location_score + salary_score + experience_score + job_type_score, 100), 2)

    reasons = []
    if matched_skills:
        reasons.append('Khớp kỹ năng: ' + ', '.join(matched_skills[:6]))
    if title_score > 0 and desired_position:
        reasons.append(f'Vị trí gần với mong muốn của bạn: {desired_position}')
    if location_score >= 6:
        reasons.append(f'Địa điểm phù hợp: {job.location}')
    if salary_score >= 5 and expected_salary:
        reasons.append(f'Mức lương đáp ứng kỳ vọng từ {int(expected_salary):,} VNĐ')
    if experience_score >= 7:
        reasons.append(f'Mức kinh nghiệm gần với yêu cầu: {candidate_level} / {job_level}')
    if job_type_score == 10 and candidate.preferred_job_type:
        reasons.append(f'Hình thức làm việc phù hợp: {job.job_type}')
    if not reasons:
        reasons.append('Công việc này có một số điểm gần với hồ sơ hiện tại của bạn.')

    return {
        'score': total,
        'skill_score': round(skill_score, 2),
        'title_score': round(title_score, 2),
        'location_score': round(location_score, 2),
        'salary_score': round(salary_score, 2),
        'experience_score': round(experience_score, 2),
        'job_type_score': round(job_type_score, 2),
        'matched_skills': matched_skills,
        'reason': ' | '.join(reasons),
        'model_version': 'matching_v5',
    }


def apply_extraction_to_candidate_profile(candidate, extraction):
    if not extraction:
        return False

    user = candidate.user
    changed = False

    if extraction.extracted_name and (not user.full_name or len(user.full_name.strip()) < 3):
        user.full_name = extraction.extracted_name.strip()
        changed = True
    if extraction.extracted_email and not user.email:
        user.email = extraction.extracted_email.strip()
        changed = True
    if extraction.extracted_phone and not user.phone:
        user.phone = extraction.extracted_phone.strip()
        changed = True

    if extraction.extracted_objective and not candidate.career_objective:
        candidate.career_objective = extraction.extracted_objective.strip()
        changed = True
    if extraction.extracted_experience and not candidate.experience:
        candidate.experience = extraction.extracted_experience.strip()
        changed = True
    if extraction.extracted_education and not candidate.education:
        candidate.education = extraction.extracted_education.strip()
        changed = True

    extracted_skills = [item.strip() for item in (extraction.extracted_skills or '').split(',') if item.strip()]
    existing_norm = {normalize_text(skill.name): skill for skill in candidate.skills if skill.name}
    for skill_name in extracted_skills:
        normalized = normalize_text(skill_name)
        if normalized in existing_norm:
            continue
        skill = Skill.query.filter(Skill.name.ilike(skill_name)).first()
        if not skill:
            skill = Skill(name=skill_name)
            db.session.add(skill)
            db.session.flush()
        candidate.skills.append(skill)
        existing_norm[normalized] = skill
        changed = True

    if changed:
        db.session.commit()
    return changed


def refresh_recommendations(candidate):
    JobRecommendation.query.filter_by(candidate_id=candidate.id).delete()
    jobs = JobPost.query.filter(JobPost.status == JobStatus.OPEN).all()
    latest_cv = candidate.cvs[0] if candidate.cvs else None
    items = []

    for job in jobs:
        if job.is_expired:
            continue
        result = build_ai_recommendation(candidate, job, latest_cv)
        if result['score'] >= 30:
            items.append(JobRecommendation(
                candidate_id=candidate.id,
                job_id=job.id,
                match_score=result['score'],
                skill_score=result['skill_score'],
                title_score=result['title_score'],
                location_score=result['location_score'],
                salary_score=result['salary_score'],
                experience_score=result['experience_score'],
                job_type_score=result['job_type_score'],
                reason=result['reason'],
                model_version=result['model_version'],
            ))

    items.sort(key=lambda item: item.match_score, reverse=True)
    for item in items[:12]:
        db.session.add(item)
    db.session.commit()
    return items[:12]


def recommend_candidates_for_job(job, limit=10):
    candidates = CandidateProfile.query.join(CandidateProfile.user).filter_by(is_active=True).all()
    ranked = []
    for candidate in candidates:
        latest_cv = candidate.cvs[0] if candidate.cvs else None
        result = build_ai_recommendation(candidate, job, latest_cv)
        if result['score'] >= 25:
            ranked.append({
                'candidate': candidate,
                'cv': latest_cv,
                'score': result['score'],
                'reason': result['reason'],
                'matched_skills': result['matched_skills'],
                'breakdown': result,
            })
    ranked.sort(key=lambda item: item['score'], reverse=True)
    return ranked[:limit]
