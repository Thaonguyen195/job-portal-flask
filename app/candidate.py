import os
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from sqlalchemy.exc import IntegrityError
from . import db
from .models import Skill, CV, Application, JobPost, JobStatus, ApplicationStatus, SavedJob, Notification
from .utils import (
    role_required, current_user, save_uploaded_cv, paginate_query, build_pagination_meta,
    delete_uploaded_file, log_activity,
)
from .services import extract_cv_info, build_ai_recommendation, refresh_recommendations, notify_user, apply_extraction_to_candidate_profile

candidate_bp = Blueprint('candidate', __name__, url_prefix='/candidate')


JOB_TYPES = ['Full-time', 'Part-time', 'Remote', 'Hybrid', 'Internship']
EXPERIENCE_LEVELS = ['Intern', 'Fresher', 'Junior', 'Middle', 'Senior']



def calculate_profile_completion(profile):
    checks = [
        bool(profile.user.full_name),
        bool(profile.user.email),
        bool(profile.user.phone),
        bool(profile.address),
        bool(profile.headline),
        bool(profile.desired_position),
        bool(profile.preferred_location),
        bool(profile.preferred_job_type),
        bool(profile.expected_salary_min),
        bool(profile.career_objective),
        bool(profile.experience),
        bool(profile.education),
        len(profile.skills) > 0,
        len(profile.cvs) > 0,
    ]
    return round(sum(1 for item in checks if item) / len(checks) * 100)



def sync_candidate_profile(user, profile, form):
    user.full_name = form.get('full_name', '').strip()
    user.email = form.get('email', '').strip().lower()
    user.phone = form.get('phone', '').strip()
    birthday = form.get('birthday')
    profile.birthday = datetime.strptime(birthday, '%Y-%m-%d').date() if birthday else None
    profile.gender = form.get('gender', '').strip()
    profile.address = form.get('address', '').strip()
    profile.headline = form.get('headline', '').strip()
    profile.desired_position = form.get('desired_position', '').strip()
    profile.preferred_location = form.get('preferred_location', '').strip()
    profile.preferred_job_type = form.get('preferred_job_type', '').strip()
    profile.expected_salary_min = form.get('expected_salary_min', type=float)
    profile.career_objective = form.get('career_objective', '').strip()
    profile.experience = form.get('experience', '').strip()
    profile.education = form.get('education', '').strip()

    skill_names = [s.strip() for s in form.get('skills', '').split(',') if s.strip()]
    profile.skills.clear()
    for skill_name in skill_names:
        skill = Skill.query.filter(Skill.name.ilike(skill_name)).first()
        if not skill:
            skill = Skill(name=skill_name)
            db.session.add(skill)
            db.session.flush()
        profile.skills.append(skill)


@candidate_bp.route('/dashboard')
@role_required('CANDIDATE')
def dashboard():
    user = current_user()
    profile = user.candidate_profile
    recommendation_items = refresh_recommendations(profile)[:4]
    recent_applications = Application.query.filter_by(candidate_id=profile.id).order_by(Application.applied_at.desc()).limit(5).all()
    stats = {
        'completion': calculate_profile_completion(profile),
        'cv_count': len(profile.cvs),
        'saved_count': SavedJob.query.filter_by(candidate_id=profile.id).count(),
        'application_count': Application.query.filter_by(candidate_id=profile.id).count(),
        'interview_count': Application.query.filter(Application.candidate_id == profile.id, Application.status.in_([ApplicationStatus.SHORTLISTED, ApplicationStatus.INTERVIEW])).count(),
    }
    return render_template('candidate/dashboard.html', profile=profile, stats=stats, recommendations=recommendation_items, applications=recent_applications)


@candidate_bp.route('/profile', methods=['GET', 'POST'])
@role_required('CANDIDATE')
def profile():
    user = current_user()
    profile = user.candidate_profile

    if request.method == 'POST':
        try:
            sync_candidate_profile(user, profile, request.form)
            new_password = request.form.get('new_password', '').strip()
            confirm_password = request.form.get('confirm_password', '').strip()
            if new_password or confirm_password:
                if len(new_password) < 6:
                    flash('Mật khẩu mới cần có ít nhất 6 ký tự.', 'danger')
                    return render_template('candidate/profile.html', profile=profile, job_types=JOB_TYPES)
                if new_password != confirm_password:
                    flash('Xác nhận mật khẩu chưa khớp.', 'danger')
                    return render_template('candidate/profile.html', profile=profile, job_types=JOB_TYPES)
                user.set_password(new_password)
            db.session.commit()
            log_activity('Cập nhật hồ sơ ứng viên', 'CandidateProfile', f'{user.full_name} cập nhật hồ sơ cá nhân.', profile.id, user)
            flash('Đã cập nhật hồ sơ cá nhân.', 'success')
            return redirect(url_for('candidate.profile'))
        except IntegrityError:
            db.session.rollback()
            flash('Email đã tồn tại.', 'danger')

    return render_template('candidate/profile.html', profile=profile, job_types=JOB_TYPES)


@candidate_bp.route('/cvs')
@role_required('CANDIDATE')
def cvs():
    profile = current_user().candidate_profile
    pagination = paginate_query(CV.query.filter_by(candidate_id=profile.id).order_by(CV.created_at.desc()), per_page=6)
    return render_template('candidate/cvs.html', cvs=pagination.items, profile=profile, pagination=build_pagination_meta(pagination))


@candidate_bp.route('/cvs/create', methods=['GET', 'POST'])
@role_required('CANDIDATE')
def create_cv():
    profile = current_user().candidate_profile
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        if not title:
            flash('Vui lòng nhập tên CV.', 'danger')
            return render_template('candidate/cv_form.html', cv=None)
        try:
            uploaded = save_uploaded_cv(request.files.get('cv_file'))
        except ValueError as exc:
            flash(str(exc), 'danger')
            return render_template('candidate/cv_form.html', cv=None)
        if not uploaded:
            flash('Vui lòng chọn file CV để tải lên.', 'danger')
            return render_template('candidate/cv_form.html', cv=None)

        cv = CV(
            candidate_id=profile.id,
            title=title,
            file_path=uploaded,
            skills=request.form.get('skills', '').strip(),
            experience_summary=request.form.get('experience_summary', '').strip(),
            education_summary=request.form.get('education_summary', '').strip(),
        )
        db.session.add(cv)
        db.session.commit()
        extract_cv_info(cv, current_app.config['UPLOAD_FOLDER'])
        log_activity('Tạo CV', 'CV', f'{current_user().full_name} tải lên CV {title}.', cv.id, current_user())
        flash('Đã thêm CV mới. Hệ thống đã đọc thông tin từ tệp CV.', 'success')
        return redirect(url_for('candidate.cv_extraction_detail', cv_id=cv.id))
    return render_template('candidate/cv_form.html', cv=None)


@candidate_bp.route('/cvs/<int:cv_id>/edit', methods=['GET', 'POST'])
@role_required('CANDIDATE')
def edit_cv(cv_id):
    profile = current_user().candidate_profile
    cv = CV.query.filter_by(id=cv_id, candidate_id=profile.id).first_or_404()
    if request.method == 'POST':
        cv.title = request.form.get('title', '').strip()
        cv.skills = request.form.get('skills', '').strip()
        cv.experience_summary = request.form.get('experience_summary', '').strip()
        cv.education_summary = request.form.get('education_summary', '').strip()
        new_file = request.files.get('cv_file')
        if new_file and new_file.filename:
            try:
                uploaded = save_uploaded_cv(new_file)
            except ValueError as exc:
                flash(str(exc), 'danger')
                return render_template('candidate/cv_form.html', cv=cv)
            delete_uploaded_file(cv.file_path)
            cv.file_path = uploaded
        db.session.commit()
        extract_cv_info(cv, current_app.config['UPLOAD_FOLDER'])
        log_activity('Cập nhật CV', 'CV', f'{current_user().full_name} cập nhật CV {cv.title}.', cv.id, current_user())
        flash('Đã cập nhật CV. Hệ thống đã đọc lại thông tin từ tệp CV.', 'success')
        return redirect(url_for('candidate.cv_extraction_detail', cv_id=cv.id))
    return render_template('candidate/cv_form.html', cv=cv)


@candidate_bp.route('/cvs/<int:cv_id>/delete', methods=['POST'])
@role_required('CANDIDATE')
def delete_cv(cv_id):
    profile = current_user().candidate_profile
    cv = CV.query.filter_by(id=cv_id, candidate_id=profile.id).first_or_404()
    if cv.applications:
        flash('CV này đã được dùng để ứng tuyển. Bạn không thể xóa.', 'warning')
        return redirect(url_for('candidate.cvs'))
    delete_uploaded_file(cv.file_path)
    log_activity('Xóa CV', 'CV', f'{current_user().full_name} xóa CV {cv.title}.', cv.id, current_user())
    db.session.delete(cv)
    db.session.commit()
    flash('Đã xóa CV.', 'info')
    return redirect(url_for('candidate.cvs'))


@candidate_bp.route('/cvs/<int:cv_id>/extraction')
@role_required('CANDIDATE')
def cv_extraction_detail(cv_id):
    profile = current_user().candidate_profile
    cv = CV.query.filter_by(id=cv_id, candidate_id=profile.id).first_or_404()
    if not cv.extraction:
        extract_cv_info(cv, current_app.config['UPLOAD_FOLDER'])
        db.session.refresh(cv)
    return render_template('candidate/cv_extraction_detail.html', cv=cv)


@candidate_bp.route('/cvs/<int:cv_id>/apply-extraction', methods=['POST'])
@role_required('CANDIDATE')
def apply_extraction(cv_id):
    profile = current_user().candidate_profile
    cv = CV.query.filter_by(id=cv_id, candidate_id=profile.id).first_or_404()
    if not cv.extraction:
        flash('CV này chưa có dữ liệu để cập nhật hồ sơ.', 'warning')
        return redirect(url_for('candidate.cv_extraction_detail', cv_id=cv.id))
    changed = apply_extraction_to_candidate_profile(profile, cv.extraction)
    if changed:
        log_activity('Cập nhật hồ sơ từ CV', 'CandidateProfile', f'{current_user().full_name} cập nhật hồ sơ từ CV {cv.title}.', profile.id, current_user())
        flash('Đã cập nhật hồ sơ ứng viên từ dữ liệu đọc được trong CV.', 'success')
    else:
        flash('Hồ sơ hiện tại đã có đủ thông tin, không có dữ liệu mới để cập nhật.', 'info')
    return redirect(url_for('candidate.profile'))


@candidate_bp.route('/jobs/<int:job_id>/apply', methods=['GET', 'POST'])
@role_required('CANDIDATE')
def apply(job_id):
    job = JobPost.query.get_or_404(job_id)
    profile = current_user().candidate_profile
    if job.status != JobStatus.OPEN or job.is_expired:
        flash('Tin tuyển dụng này hiện không còn nhận hồ sơ.', 'warning')
        return redirect(url_for('main.job_detail', job_id=job.id))
    if Application.query.filter_by(job_id=job.id, candidate_id=profile.id).first():
        flash('Bạn đã ứng tuyển vào vị trí này rồi.', 'warning')
        return redirect(url_for('candidate.applications'))
    cvs = CV.query.filter_by(candidate_id=profile.id).order_by(CV.created_at.desc()).all()

    if request.method == 'POST':
        cv_id = request.form.get('cv_id', type=int)
        cover_letter = request.form.get('cover_letter', '').strip()
        selected_cv = CV.query.filter_by(id=cv_id, candidate_id=profile.id).first()
        if not selected_cv:
            flash('Vui lòng chọn CV hợp lệ.', 'danger')
            return render_template('candidate/apply.html', job=job, cvs=cvs)

        result = build_ai_recommendation(profile, job, selected_cv)
        application = Application(
            job_id=job.id,
            candidate_id=profile.id,
            cv_id=selected_cv.id,
            cover_letter=cover_letter,
            status=ApplicationStatus.SUBMITTED,
            match_score=result['score'],
        )
        db.session.add(application)
        notify_user(current_user(), 'Nộp hồ sơ thành công', f'Bạn đã nộp hồ sơ vào vị trí "{job.title}" tại {job.employer.company_name}.', url_for('candidate.applications'))
        notify_user(job.employer.user, 'Có hồ sơ ứng tuyển mới', f'{current_user().full_name} vừa nộp hồ sơ vào vị trí "{job.title}".', url_for('employer.applications'))
        log_activity('Nộp hồ sơ ứng tuyển', 'Application', f'{current_user().full_name} ứng tuyển vào vị trí {job.title}.', None, current_user())
        db.session.commit()
        flash('Đã gửi hồ sơ ứng tuyển.', 'success')
        return redirect(url_for('candidate.applications'))
    return render_template('candidate/apply.html', job=job, cvs=cvs)


@candidate_bp.route('/applications')
@role_required('CANDIDATE')
def applications():
    profile = current_user().candidate_profile
    status = request.args.get('status', '').strip()
    keyword = request.args.get('keyword', '').strip()
    query = Application.query.filter_by(candidate_id=profile.id)
    if status:
        query = query.filter(Application.status == ApplicationStatus(status))
    if keyword:
        query = query.join(JobPost).filter(JobPost.title.ilike(f'%{keyword}%'))
    pagination = paginate_query(query.order_by(Application.applied_at.desc()), per_page=6)
    return render_template('candidate/applications.html', applications=pagination.items, pagination=build_pagination_meta(pagination))


@candidate_bp.route('/applications/<int:application_id>')
@role_required('CANDIDATE')
def application_detail(application_id):
    profile = current_user().candidate_profile
    application = Application.query.filter_by(id=application_id, candidate_id=profile.id).first_or_404()
    return render_template('candidate/application_detail.html', application=application)


@candidate_bp.route('/applications/<int:application_id>/cancel', methods=['POST'])
@role_required('CANDIDATE')
def cancel_application(application_id):
    profile = current_user().candidate_profile
    application = Application.query.filter_by(id=application_id, candidate_id=profile.id).first_or_404()
    if application.status in [ApplicationStatus.ACCEPTED, ApplicationStatus.REJECTED]:
        flash('Hồ sơ này không thể hủy ở trạng thái hiện tại.', 'warning')
        return redirect(url_for('candidate.application_detail', application_id=application.id))
    application.status = ApplicationStatus.CANCELED
    notify_user(application.job.employer.user, 'Ứng viên rút hồ sơ', f'{current_user().full_name} đã rút hồ sơ khỏi vị trí "{application.job.title}".', url_for('employer.application_detail', application_id=application.id))
    log_activity('Hủy hồ sơ ứng tuyển', 'Application', f'{current_user().full_name} hủy hồ sơ cho vị trí {application.job.title}.', application.id, current_user())
    db.session.commit()
    flash('Bạn đã rút hồ sơ ứng tuyển.', 'info')
    return redirect(url_for('candidate.applications'))


@candidate_bp.route('/saved-jobs')
@role_required('CANDIDATE')
def saved_jobs():
    profile = current_user().candidate_profile
    query = SavedJob.query.filter_by(candidate_id=profile.id).order_by(SavedJob.saved_at.desc())
    pagination = paginate_query(query, per_page=6)
    return render_template('candidate/saved_jobs.html', saved_jobs=pagination.items, pagination=build_pagination_meta(pagination))


@candidate_bp.route('/notifications')
@role_required('CANDIDATE')
def notifications():
    query = Notification.query.filter_by(user_id=current_user().id).order_by(Notification.created_at.desc())
    pagination = paginate_query(query, per_page=8)
    return render_template('candidate/notifications.html', notifications=pagination.items, pagination=build_pagination_meta(pagination))




@candidate_bp.route('/notifications/read-all', methods=['POST'])
@role_required('CANDIDATE')
def read_all_notifications():
    user = current_user()
    Notification.query.filter_by(user_id=user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    flash('Đã đánh dấu tất cả thông báo là đã đọc.', 'success')
    return redirect(url_for('candidate.notifications'))

@candidate_bp.route('/notifications/<int:notification_id>/read', methods=['POST'])
@role_required('CANDIDATE')
def read_notification(notification_id):
    item = Notification.query.filter_by(id=notification_id, user_id=current_user().id).first_or_404()
    item.is_read = True
    db.session.commit()
    return redirect(item.link or url_for('candidate.notifications'))
