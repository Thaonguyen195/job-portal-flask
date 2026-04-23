from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash
from . import db
from .models import (
    EmployerProfile, JobCategory, JobPost, JobStatus, Application, ApplicationStatus,
    CandidateProfile, Skill, CV, Notification, User
)
from .utils import role_required, current_user, paginate_query, build_pagination_meta, log_activity, application_status_label
from .services import recommend_candidates_for_job, notify_user, build_ai_recommendation

employer_bp = Blueprint('employer', __name__, url_prefix='/employer')

JOB_TYPES = ['Full-time', 'Part-time', 'Remote', 'Hybrid', 'Internship']
EXPERIENCE_LEVELS = ['Intern', 'Fresher', 'Junior', 'Middle', 'Senior']


def get_employer_dashboard_data(employer):
    jobs = JobPost.query.filter_by(employer_id=employer.id).order_by(JobPost.created_at.desc()).all()
    applications = Application.query.join(JobPost).filter(JobPost.employer_id == employer.id).order_by(Application.applied_at.desc()).all()
    stats = {
        'job_count': len(jobs),
        'open_count': len([item for item in jobs if item.status == JobStatus.OPEN]),
        'application_count': len(applications),
        'interview_count': len([item for item in applications if item.status in [ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW]]),
        'accepted_count': len([item for item in applications if item.status == ApplicationStatus.ACCEPTED]),
    }
    return jobs, applications, stats



def validate_job_form(form):
    required = ['category_id', 'title', 'description', 'requirement', 'location', 'job_type']
    for key in required:
        if not form.get(key, '').strip():
            raise ValueError('Vui lòng nhập đầy đủ các trường bắt buộc.')
    deadline_str = form.get('deadline', '').strip()
    if not deadline_str:
        raise ValueError('Vui lòng chọn hạn nộp hồ sơ.')
    deadline = datetime.strptime(deadline_str, '%Y-%m-%d').date()
    if deadline < date.today():
        raise ValueError('Hạn nộp hồ sơ phải từ hôm nay trở đi.')
    salary_min = form.get('salary_min', type=float)
    salary_max = form.get('salary_max', type=float)
    if salary_min and salary_max and salary_min > salary_max:
        raise ValueError('Lương tối thiểu không được lớn hơn lương tối đa.')
    return deadline


@employer_bp.route('/dashboard')
@role_required('EMPLOYER')
def dashboard():
    employer = current_user().employer_profile
    jobs, applications, stats = get_employer_dashboard_data(employer)
    latest_notifications = Notification.query.filter_by(user_id=current_user().id).order_by(Notification.created_at.desc()).limit(5).all()
    return render_template('employer/dashboard.html', employer=employer, jobs=jobs[:6], applications=applications[:8], stats=stats, notifications=latest_notifications)


@employer_bp.route('/profile', methods=['GET', 'POST'])
@role_required('EMPLOYER')
def profile():
    user = current_user()
    employer = user.employer_profile
    if request.method == 'POST':
        user.full_name = request.form.get('full_name', '').strip()
        user.phone = request.form.get('phone', '').strip()
        employer.company_name = request.form.get('company_name', '').strip()
        employer.company_email = request.form.get('company_email', '').strip().lower()
        employer.company_phone = request.form.get('company_phone', '').strip()
        employer.company_address = request.form.get('company_address', '').strip()
        employer.website = request.form.get('website', '').strip()
        employer.company_description = request.form.get('company_description', '').strip()
        new_password = request.form.get('new_password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        if new_password or confirm_password:
            if len(new_password) < 6:
                flash('Mật khẩu mới cần có ít nhất 6 ký tự.', 'danger')
                return render_template('employer/profile.html', employer=employer)
            if new_password != confirm_password:
                flash('Xác nhận mật khẩu chưa khớp.', 'danger')
                return render_template('employer/profile.html', employer=employer)
            user.set_password(new_password)
        db.session.commit()
        log_activity('Cập nhật hồ sơ doanh nghiệp', 'EmployerProfile', f'{employer.company_name} cập nhật hồ sơ doanh nghiệp.', employer.id, user)
        flash('Đã cập nhật hồ sơ doanh nghiệp.', 'success')
        return redirect(url_for('employer.profile'))
    return render_template('employer/profile.html', employer=employer)


@employer_bp.route('/jobs')
@role_required('EMPLOYER')
def jobs():
    employer = current_user().employer_profile
    status = request.args.get('status', '').strip()
    keyword = request.args.get('keyword', '').strip()

    query = JobPost.query.filter_by(employer_id=employer.id)
    if status:
        query = query.filter(JobPost.status == JobStatus(status))
    if keyword:
        like = f"%{keyword}%"
        query = query.filter((JobPost.title.ilike(like)) | (JobPost.location.ilike(like)))
    query = query.order_by(JobPost.created_at.desc())
    pagination = paginate_query(query, per_page=6)
    return render_template('employer/jobs.html', jobs=pagination.items, employer=employer, pagination=build_pagination_meta(pagination))


@employer_bp.route('/jobs/create', methods=['GET', 'POST'])
@role_required('EMPLOYER')
def create_job():
    employer = current_user().employer_profile
    if not employer.is_verified or not current_user().is_active:
        flash('Tài khoản doanh nghiệp cần được xác thực trước khi đăng tin.', 'danger')
        return redirect(url_for('employer.dashboard'))

    categories = JobCategory.query.order_by(JobCategory.name.asc()).all()
    if request.method == 'POST':
        try:
            deadline = validate_job_form(request.form)
        except ValueError as exc:
            flash(str(exc), 'danger')
            return render_template('employer/job_form.html', categories=categories, job=None, job_types=JOB_TYPES, levels=EXPERIENCE_LEVELS)

        status = JobStatus.DRAFT if request.form.get('action') == 'save_draft' else JobStatus.OPEN
        job = JobPost(
            employer_id=employer.id,
            category_id=request.form.get('category_id', type=int),
            title=request.form.get('title').strip(),
            description=request.form.get('description').strip(),
            requirement=request.form.get('requirement').strip(),
            salary_min=request.form.get('salary_min', type=float),
            salary_max=request.form.get('salary_max', type=float),
            location=request.form.get('location').strip(),
            job_type=request.form.get('job_type').strip(),
            experience_level=request.form.get('experience_level', '').strip(),
            quantity=request.form.get('quantity', type=int) or 1,
            deadline=deadline,
            status=status,
        )
        db.session.add(job)
        log_activity('Đăng tin tuyển dụng', 'JobPost', f'{employer.company_name} tạo tin {job.title}.', None, current_user())
        db.session.commit()
        flash('Đã lưu tin tuyển dụng.' if status == JobStatus.DRAFT else 'Đăng tin tuyển dụng thành công.', 'success')
        return redirect(url_for('employer.jobs'))
    return render_template('employer/job_form.html', categories=categories, job=None, job_types=JOB_TYPES, levels=EXPERIENCE_LEVELS)


@employer_bp.route('/jobs/<int:job_id>/edit', methods=['GET', 'POST'])
@role_required('EMPLOYER')
def edit_job(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    categories = JobCategory.query.order_by(JobCategory.name.asc()).all()

    if request.method == 'POST':
        try:
            deadline = validate_job_form(request.form)
        except ValueError as exc:
            flash(str(exc), 'danger')
            return render_template('employer/job_form.html', categories=categories, job=job, job_types=JOB_TYPES, levels=EXPERIENCE_LEVELS)

        job.category_id = request.form.get('category_id', type=int)
        job.title = request.form.get('title').strip()
        job.description = request.form.get('description').strip()
        job.requirement = request.form.get('requirement').strip()
        job.salary_min = request.form.get('salary_min', type=float)
        job.salary_max = request.form.get('salary_max', type=float)
        job.location = request.form.get('location').strip()
        job.job_type = request.form.get('job_type').strip()
        job.experience_level = request.form.get('experience_level', '').strip()
        job.quantity = request.form.get('quantity', type=int) or 1
        job.deadline = deadline
        job.status = JobStatus.DRAFT if request.form.get('action') == 'save_draft' else JobStatus.OPEN
        log_activity('Cập nhật tin tuyển dụng', 'JobPost', f'{employer.company_name} cập nhật tin {job.title}.', job.id, current_user())
        db.session.commit()
        flash('Đã cập nhật tin tuyển dụng.', 'success')
        return redirect(url_for('employer.jobs'))
    return render_template('employer/job_form.html', categories=categories, job=job, job_types=JOB_TYPES, levels=EXPERIENCE_LEVELS)


@employer_bp.route('/jobs/<int:job_id>/detail')
@role_required('EMPLOYER')
def job_detail(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    applications = Application.query.filter_by(job_id=job.id).order_by(Application.applied_at.desc()).all()
    ai_candidates = recommend_candidates_for_job(job, limit=5)
    return render_template('employer/job_detail.html', job=job, applications=applications, ai_candidates=ai_candidates)


@employer_bp.route('/jobs/<int:job_id>/close', methods=['POST'])
@role_required('EMPLOYER')
def close_job(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    job.status = JobStatus.CLOSED
    log_activity('Đóng tin tuyển dụng', 'JobPost', f'{employer.company_name} đóng tin {job.title}.', job.id, current_user())
    db.session.commit()
    flash('Đã đóng tin tuyển dụng.', 'info')
    return redirect(request.referrer or url_for('employer.jobs'))


@employer_bp.route('/jobs/<int:job_id>/publish', methods=['POST'])
@role_required('EMPLOYER')
def publish_job(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    if job.deadline < date.today():
        flash('Bạn cần cập nhật lại hạn nộp trước khi mở tuyển.', 'danger')
        return redirect(url_for('employer.edit_job', job_id=job.id))
    job.status = JobStatus.OPEN
    log_activity('Mở lại tin tuyển dụng', 'JobPost', f'{employer.company_name} mở lại tin {job.title}.', job.id, current_user())
    db.session.commit()
    flash('Đã mở tuyển lại.', 'success')
    return redirect(request.referrer or url_for('employer.jobs'))


@employer_bp.route('/jobs/<int:job_id>/delete', methods=['POST'])
@role_required('EMPLOYER')
def delete_job(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    log_activity('Xóa tin tuyển dụng', 'JobPost', f'{employer.company_name} xóa tin {job.title}.', job.id, current_user())
    db.session.delete(job)
    db.session.commit()
    flash('Đã xóa tin tuyển dụng.', 'info')
    return redirect(url_for('employer.jobs'))


@employer_bp.route('/jobs/<int:job_id>/ai-candidates')
@role_required('EMPLOYER')
def ai_candidates(job_id):
    employer = current_user().employer_profile
    job = JobPost.query.filter_by(id=job_id, employer_id=employer.id).first_or_404()
    suggestions = recommend_candidates_for_job(job)
    return render_template('employer/ai_candidates.html', job=job, suggestions=suggestions)


@employer_bp.route('/applications')
@role_required('EMPLOYER')
def applications():
    employer = current_user().employer_profile
    job_id = request.args.get('job_id', type=int)
    status = request.args.get('status', '')
    keyword = request.args.get('keyword', '').strip()

    query = Application.query.join(JobPost).join(CandidateProfile).filter(JobPost.employer_id == employer.id)
    if job_id:
        query = query.filter(Application.job_id == job_id)
    if status:
        query = query.filter(Application.status == ApplicationStatus(status))
    if keyword:
        like = f'%{keyword}%'
        query = query.join(CandidateProfile.user).filter((User.full_name.ilike(like)) | (JobPost.title.ilike(like)))
    query = query.order_by(Application.applied_at.desc())

    pagination = paginate_query(query, per_page=8)
    jobs = JobPost.query.filter_by(employer_id=employer.id).order_by(JobPost.created_at.desc()).all()
    return render_template('employer/applications.html', applications=pagination.items, jobs=jobs, pagination=build_pagination_meta(pagination))


@employer_bp.route('/applications/<int:application_id>')
@role_required('EMPLOYER')
def application_detail(application_id):
    employer = current_user().employer_profile
    application = Application.query.join(JobPost).filter(JobPost.employer_id == employer.id, Application.id == application_id).first_or_404()
    return render_template('employer/application_detail.html', application=application)


@employer_bp.route('/applications/<int:application_id>/update', methods=['POST'])
@role_required('EMPLOYER')
def update_application(application_id):
    employer = current_user().employer_profile
    application = Application.query.join(JobPost).filter(JobPost.employer_id == employer.id, Application.id == application_id).first_or_404()
    application.status = ApplicationStatus(request.form.get('status'))
    application.recruiter_note = request.form.get('recruiter_note', '').strip()
    candidate_user = application.candidate.user
    message = f'Hồ sơ của bạn cho vị trí "{application.job.title}" vừa được cập nhật sang trạng thái: {application_status_label(application.status.value)}.'
    notify_user(candidate_user, 'Cập nhật hồ sơ ứng tuyển', message, url_for('candidate.application_detail', application_id=application.id))
    log_activity('Cập nhật trạng thái hồ sơ', 'Application', f'{employer.company_name} cập nhật hồ sơ {application.id} sang {application.status.value}.', application.id, current_user())
    db.session.commit()
    flash('Đã cập nhật trạng thái hồ sơ.', 'success')
    return redirect(request.referrer or url_for('employer.application_detail', application_id=application.id))


@employer_bp.route('/candidates')
@role_required('EMPLOYER')
def candidates():
    keyword = request.args.get('keyword', '').strip()
    skill_id = request.args.get('skill_id', type=int)
    location = request.args.get('location', '').strip()
    education = request.args.get('education', '').strip()
    experience = request.args.get('experience', '').strip()
    query = CandidateProfile.query.join(CandidateProfile.user).filter(User.is_active.is_(True))
    if keyword:
        like = f'%{keyword}%'
        query = query.filter(
            CandidateProfile.desired_position.ilike(like) |
            CandidateProfile.address.ilike(like) |
            User.full_name.ilike(like)
        )
    if location:
        query = query.filter(CandidateProfile.address.ilike(f'%{location}%'))
    if education:
        query = query.filter(CandidateProfile.education.ilike(f'%{education}%'))
    if experience:
        query = query.filter(CandidateProfile.experience.ilike(f'%{experience}%'))
    if skill_id:
        query = query.join(CandidateProfile.skills).filter(Skill.id == skill_id)
    pagination = paginate_query(query.order_by(CandidateProfile.updated_at.desc()), per_page=8)
    skills = Skill.query.order_by(Skill.name.asc()).all()
    return render_template('employer/candidates.html', candidates=pagination.items, skills=skills, pagination=build_pagination_meta(pagination))




@employer_bp.route('/applications/<int:application_id>/contact', methods=['POST'])
@role_required('EMPLOYER')
def contact_candidate(application_id):
    employer = current_user().employer_profile
    application = Application.query.join(JobPost).filter(JobPost.employer_id == employer.id, Application.id == application_id).first_or_404()
    subject = request.form.get('subject', '').strip() or f'Trao đổi về vị trí {application.job.title}'
    message = request.form.get('message', '').strip()
    if not message:
        flash('Vui lòng nhập nội dung liên hệ.', 'danger')
        return redirect(url_for('employer.application_detail', application_id=application.id))
    notify_user(application.candidate.user, subject, message, url_for('candidate.application_detail', application_id=application.id))
    log_activity('Liên hệ ứng viên', 'Application', f'{employer.company_name} gửi liên hệ cho ứng viên {application.candidate.user.full_name}.', application.id, current_user())
    db.session.commit()
    flash('Đã gửi thông báo đến ứng viên.', 'success')
    return redirect(url_for('employer.application_detail', application_id=application.id))

@employer_bp.route('/candidates/<int:candidate_id>')
@role_required('EMPLOYER')
def candidate_detail(candidate_id):
    candidate = CandidateProfile.query.get_or_404(candidate_id)
    latest_cv = candidate.cvs[0] if candidate.cvs else None
    return render_template('employer/candidate_detail.html', candidate=candidate, latest_cv=latest_cv)


@employer_bp.route('/results')
@role_required('EMPLOYER')
def results():
    employer = current_user().employer_profile
    jobs = JobPost.query.filter_by(employer_id=employer.id).order_by(JobPost.created_at.desc()).all()
    rows = []
    summary = {'total': 0, 'shortlisted': 0, 'interview': 0, 'accepted': 0}
    for job in jobs:
        apps = Application.query.filter_by(job_id=job.id).all()
        row = {
            'job': job,
            'total': len(apps),
            'reviewing': sum(1 for item in apps if item.status == ApplicationStatus.REVIEWING),
            'shortlisted': sum(1 for item in apps if item.status == ApplicationStatus.SHORTLISTED),
            'interview': sum(1 for item in apps if item.status == ApplicationStatus.INTERVIEW),
            'accepted': sum(1 for item in apps if item.status == ApplicationStatus.ACCEPTED),
            'rejected': sum(1 for item in apps if item.status == ApplicationStatus.REJECTED),
        }
        rows.append(row)
        summary['total'] += row['total']
        summary['shortlisted'] += row['shortlisted']
        summary['interview'] += row['interview']
        summary['accepted'] += row['accepted']
    return render_template('employer/results.html', rows=rows, summary=summary)
