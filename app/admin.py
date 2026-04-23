from flask import Blueprint, render_template, redirect, url_for, flash, request
from sqlalchemy.exc import IntegrityError
from . import db
from .models import (
    User, UserRole, EmployerProfile, CandidateProfile, JobPost, Application,
    JobStatus, JobCategory, Skill, CV, CVExtraction, SiteContent, SystemActivity,
    ApplicationStatus
)
from .utils import role_required, paginate_query, build_pagination_meta, log_activity, application_status_label, job_status_label
from .services import notify_user, ensure_site_content

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')



def build_stats():
    return {
        'user_count': User.query.count(),
        'candidate_count': User.query.filter_by(role=UserRole.CANDIDATE).count(),
        'employer_count': User.query.filter_by(role=UserRole.EMPLOYER).count(),
        'job_count': JobPost.query.count(),
        'application_count': Application.query.count(),
        'pending_verify': EmployerProfile.query.filter_by(is_verified=False).count(),
        'open_jobs': JobPost.query.filter_by(status=JobStatus.OPEN).count(),
        'hidden_jobs': JobPost.query.filter_by(status=JobStatus.HIDDEN).count(),
        'cv_count': CV.query.count(),
    }


@admin_bp.route('/dashboard')
@role_required('ADMIN')
def dashboard():
    stats = build_stats()
    latest_users = User.query.order_by(User.created_at.desc()).limit(6).all()
    latest_jobs = JobPost.query.order_by(JobPost.created_at.desc()).limit(8).all()
    latest_applications = Application.query.order_by(Application.applied_at.desc()).limit(8).all()
    latest_activities = SystemActivity.query.order_by(SystemActivity.created_at.desc()).limit(8).all()
    return render_template('admin/dashboard.html', stats=stats, users=latest_users, jobs=latest_jobs, applications=latest_applications, activities=latest_activities)




@admin_bp.route('/users/create', methods=['POST'])
@role_required('ADMIN')
def create_user():
    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip().lower()
    password = request.form.get('password', '').strip() or '123456'
    phone = request.form.get('phone', '').strip()
    role_value = request.form.get('role', 'CANDIDATE').strip()

    if not full_name or not email or role_value not in [item.value for item in UserRole]:
        flash('Vui lòng nhập đầy đủ họ tên, email và vai trò.', 'danger')
        return redirect(url_for('admin.users'))

    if User.query.filter_by(email=email).first():
        flash('Email đã tồn tại.', 'danger')
        return redirect(url_for('admin.users'))

    user = User(full_name=full_name, email=email, phone=phone, role=UserRole(role_value), is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    if user.role == UserRole.CANDIDATE:
        db.session.add(CandidateProfile(user_id=user.id))
    elif user.role == UserRole.EMPLOYER:
        db.session.add(EmployerProfile(user_id=user.id, company_name=full_name, company_email=email))

    log_activity('Tạo tài khoản', 'User', f'Admin tạo tài khoản {email}.', user.id)
    db.session.commit()
    flash('Đã thêm tài khoản mới.', 'success')
    return redirect(url_for('admin.users'))

@admin_bp.route('/users')
@role_required('ADMIN')
def users():
    keyword = request.args.get('keyword', '').strip()
    role = request.args.get('role', '').strip()
    status = request.args.get('status', '').strip()

    query = User.query.order_by(User.created_at.desc())
    if keyword:
        like = f"%{keyword}%"
        query = query.filter((User.full_name.ilike(like)) | (User.email.ilike(like)))
    if role:
        query = query.filter(User.role == UserRole(role))
    if status == 'active':
        query = query.filter(User.is_active.is_(True))
    elif status == 'inactive':
        query = query.filter(User.is_active.is_(False))

    pagination = paginate_query(query, per_page=8)
    return render_template('admin/users.html', users=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/users/<int:user_id>', methods=['GET', 'POST'])
@role_required('ADMIN')
def user_detail(user_id):
    user = User.query.get_or_404(user_id)
    if request.method == 'POST':
        try:
            old_role = user.role.value
            user.full_name = request.form.get('full_name', '').strip()
            user.email = request.form.get('email', '').strip().lower()
            user.phone = request.form.get('phone', '').strip()
            new_role = request.form.get('role', '').strip()
            if new_role and new_role in [item.value for item in UserRole] and user.role != UserRole.ADMIN:
                old_role_enum = user.role
                user.role = UserRole(new_role)
                if old_role_enum != user.role:
                    if user.role == UserRole.CANDIDATE and not user.candidate_profile:
                        if user.employer_profile:
                            db.session.delete(user.employer_profile)
                            db.session.flush()
                        db.session.add(CandidateProfile(user_id=user.id))
                    elif user.role == UserRole.EMPLOYER and not user.employer_profile:
                        if user.candidate_profile:
                            db.session.delete(user.candidate_profile)
                            db.session.flush()
                        db.session.add(EmployerProfile(user_id=user.id, company_name=user.full_name, company_email=user.email))
                    elif user.role == UserRole.ADMIN:
                        if user.candidate_profile:
                            db.session.delete(user.candidate_profile)
                        if user.employer_profile:
                            db.session.delete(user.employer_profile)
            new_password = request.form.get('new_password', '').strip()
            confirm_password = request.form.get('confirm_password', '').strip()
            if new_password or confirm_password:
                if len(new_password) < 6:
                    flash('Mật khẩu mới cần có ít nhất 6 ký tự.', 'danger')
                    return render_template('admin/user_detail.html', user=user, stats=build_stats())
                if new_password != confirm_password:
                    flash('Xác nhận mật khẩu chưa khớp.', 'danger')
                    return render_template('admin/user_detail.html', user=user, stats=build_stats())
                user.set_password(new_password)
            db.session.commit()
            log_activity('Cập nhật tài khoản', 'User', f'Admin cập nhật tài khoản {user.email} ({old_role} -> {user.role.value}).', user.id)
            flash('Đã cập nhật người dùng.', 'success')
            return redirect(url_for('admin.user_detail', user_id=user.id))
        except IntegrityError:
            db.session.rollback()
            flash('Email đã tồn tại.', 'danger')
    return render_template('admin/user_detail.html', user=user, stats=build_stats())


@admin_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@role_required('ADMIN')
def toggle_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.role == UserRole.ADMIN:
        flash('Không thể khóa tài khoản quản trị viên.', 'warning')
        return redirect(request.referrer or url_for('admin.users'))
    user.is_active = not user.is_active
    action = 'Mở khóa' if user.is_active else 'Khóa tài khoản'
    notify_user(user, 'Cập nhật trạng thái tài khoản', f'Tài khoản của bạn vừa được {"mở khóa" if user.is_active else "tạm khóa"} bởi quản trị viên.')
    log_activity(action, 'User', f'Admin {"mở khóa" if user.is_active else "khóa"} tài khoản {user.email}.', user.id)
    db.session.commit()
    flash('Đã cập nhật trạng thái tài khoản.', 'success')
    return redirect(request.referrer or url_for('admin.users'))


@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@role_required('ADMIN')
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.role == UserRole.ADMIN:
        flash('Không thể xóa tài khoản quản trị viên.', 'warning')
        return redirect(request.referrer or url_for('admin.users'))
    log_activity('Xóa tài khoản', 'User', f'Admin xóa tài khoản {user.email}.', user.id)
    db.session.delete(user)
    db.session.commit()
    flash('Đã xóa người dùng.', 'info')
    return redirect(url_for('admin.users'))


@admin_bp.route('/candidates')
@role_required('ADMIN')
def candidates():
    query = CandidateProfile.query.join(CandidateProfile.user).order_by(CandidateProfile.updated_at.desc())
    pagination = paginate_query(query, per_page=8)
    return render_template('admin/candidates.html', candidates=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/employers')
@role_required('ADMIN')
def employers():
    keyword = request.args.get('keyword', '').strip()
    status = request.args.get('status', '').strip()

    query = EmployerProfile.query.join(EmployerProfile.user).order_by(EmployerProfile.updated_at.desc())
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            (EmployerProfile.company_name.ilike(like)) |
            (EmployerProfile.company_email.ilike(like)) |
            (User.full_name.ilike(like))
        )
    if status == 'verified':
        query = query.filter(EmployerProfile.is_verified.is_(True))
    elif status == 'pending':
        query = query.filter(EmployerProfile.is_verified.is_(False))

    pagination = paginate_query(query, per_page=8)
    return render_template('admin/employers.html', employers=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/employers/<int:employer_id>/verify', methods=['POST'])
@role_required('ADMIN')
def verify_employer(employer_id):
    employer = EmployerProfile.query.get_or_404(employer_id)
    employer.is_verified = not employer.is_verified
    notify_user(employer.user, 'Cập nhật xác thực doanh nghiệp', f'Hồ sơ doanh nghiệp của bạn vừa được {"xác thực" if employer.is_verified else "chuyển về trạng thái chờ duyệt"}.', url_for('employer.profile'))
    log_activity('Xác thực doanh nghiệp', 'EmployerProfile', f'Admin cập nhật xác thực cho {employer.company_name}.', employer.id)
    db.session.commit()
    flash('Đã cập nhật trạng thái xác thực doanh nghiệp.', 'success')
    return redirect(request.referrer or url_for('admin.employers'))


@admin_bp.route('/jobs')
@role_required('ADMIN')
def jobs():
    keyword = request.args.get('keyword', '').strip()
    status = request.args.get('status', '').strip()
    employer_id = request.args.get('employer_id', type=int)

    query = JobPost.query.order_by(JobPost.created_at.desc())
    if keyword:
        like = f"%{keyword}%"
        query = query.filter((JobPost.title.ilike(like)) | (JobPost.location.ilike(like)))
    if status:
        query = query.filter(JobPost.status == JobStatus(status))
    if employer_id:
        query = query.filter(JobPost.employer_id == employer_id)

    pagination = paginate_query(query, per_page=8)
    employers = EmployerProfile.query.order_by(EmployerProfile.company_name.asc()).all()
    return render_template('admin/jobs.html', jobs=pagination.items, employers=employers, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/jobs/<int:job_id>/status', methods=['POST'])
@role_required('ADMIN')
def change_job_status(job_id):
    job = JobPost.query.get_or_404(job_id)
    status = request.form.get('status', '')
    note = request.form.get('admin_note', '').strip()
    job.status = JobStatus(status)
    job.admin_note = note
    notify_user(job.employer.user, 'Cập nhật tin tuyển dụng', f'Tin "{job.title}" vừa được quản trị viên cập nhật sang trạng thái: {job_status_label(job.status.value)}.', url_for('employer.jobs'))
    log_activity('Duyệt/ẩn tin tuyển dụng', 'JobPost', f'Admin cập nhật trạng thái tin {job.title} sang {job.status.value}.', job.id)
    db.session.commit()
    flash('Đã cập nhật trạng thái tin tuyển dụng.', 'success')
    return redirect(request.referrer or url_for('admin.jobs'))


@admin_bp.route('/jobs/<int:job_id>/delete', methods=['POST'])
@role_required('ADMIN')
def delete_job(job_id):
    job = JobPost.query.get_or_404(job_id)
    notify_user(job.employer.user, 'Tin tuyển dụng bị xóa', f'Tin tuyển dụng "{job.title}" đã bị quản trị viên xóa khỏi website.')
    log_activity('Xóa tin tuyển dụng', 'JobPost', f'Admin xóa tin {job.title}.', job.id)
    db.session.delete(job)
    db.session.commit()
    flash('Đã xóa tin tuyển dụng.', 'info')
    return redirect(request.referrer or url_for('admin.jobs'))


@admin_bp.route('/jobs/<int:job_id>/featured', methods=['POST'])
@role_required('ADMIN')
def toggle_featured_job(job_id):
    job = JobPost.query.get_or_404(job_id)
    job.is_featured = not job.is_featured
    log_activity('Cập nhật tin nổi bật', 'JobPost', f'Admin cập nhật trạng thái nổi bật cho tin {job.title}.', job.id)
    db.session.commit()
    flash('Đã cập nhật trạng thái nổi bật của tin tuyển dụng.', 'success')
    return redirect(request.referrer or url_for('admin.jobs'))


@admin_bp.route('/categories', methods=['GET', 'POST'])
@role_required('ADMIN')
def categories():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        if not name:
            flash('Vui lòng nhập tên danh mục.', 'danger')
        else:
            db.session.add(JobCategory(name=name, description=description))
            log_activity('Tạo danh mục', 'JobCategory', f'Admin tạo danh mục {name}.')
            db.session.commit()
            flash('Đã thêm danh mục mới.', 'success')
        return redirect(url_for('admin.categories'))
    pagination = paginate_query(JobCategory.query.order_by(JobCategory.name.asc()), per_page=8)
    return render_template('admin/categories.html', categories=pagination.items, pagination=build_pagination_meta(pagination), stats=build_stats())


@admin_bp.route('/categories/<int:category_id>/edit', methods=['POST'])
@role_required('ADMIN')
def edit_category(category_id):
    category = JobCategory.query.get_or_404(category_id)
    category.name = request.form.get('name', '').strip()
    category.description = request.form.get('description', '').strip()
    log_activity('Cập nhật danh mục', 'JobCategory', f'Admin cập nhật danh mục {category.name}.', category.id)
    db.session.commit()
    flash('Đã cập nhật danh mục.', 'success')
    return redirect(url_for('admin.categories'))


@admin_bp.route('/categories/<int:category_id>/delete', methods=['POST'])
@role_required('ADMIN')
def delete_category(category_id):
    category = JobCategory.query.get_or_404(category_id)
    if category.jobs:
        flash('Không thể xóa danh mục đang có tin tuyển dụng.', 'warning')
        return redirect(url_for('admin.categories'))
    log_activity('Xóa danh mục', 'JobCategory', f'Admin xóa danh mục {category.name}.', category.id)
    db.session.delete(category)
    db.session.commit()
    flash('Đã xóa danh mục.', 'info')
    return redirect(url_for('admin.categories'))


@admin_bp.route('/skills', methods=['GET', 'POST'])
@role_required('ADMIN')
def skills():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('Vui lòng nhập tên kỹ năng.', 'danger')
        else:
            db.session.add(Skill(name=name))
            log_activity('Tạo kỹ năng', 'Skill', f'Admin thêm kỹ năng {name}.')
            db.session.commit()
            flash('Đã thêm kỹ năng mới.', 'success')
        return redirect(url_for('admin.skills'))
    pagination = paginate_query(Skill.query.order_by(Skill.name.asc()), per_page=10)
    return render_template('admin/skills.html', skills=pagination.items, pagination=build_pagination_meta(pagination), stats=build_stats())


@admin_bp.route('/skills/<int:skill_id>/edit', methods=['POST'])
@role_required('ADMIN')
def edit_skill(skill_id):
    skill = Skill.query.get_or_404(skill_id)
    skill.name = request.form.get('name', '').strip()
    log_activity('Cập nhật kỹ năng', 'Skill', f'Admin cập nhật kỹ năng {skill.name}.', skill.id)
    db.session.commit()
    flash('Đã cập nhật kỹ năng.', 'success')
    return redirect(url_for('admin.skills'))


@admin_bp.route('/skills/<int:skill_id>/delete', methods=['POST'])
@role_required('ADMIN')
def delete_skill(skill_id):
    skill = Skill.query.get_or_404(skill_id)
    if skill.candidates:
        flash('Không thể xóa kỹ năng đang được sử dụng.', 'warning')
        return redirect(url_for('admin.skills'))
    log_activity('Xóa kỹ năng', 'Skill', f'Admin xóa kỹ năng {skill.name}.', skill.id)
    db.session.delete(skill)
    db.session.commit()
    flash('Đã xóa kỹ năng.', 'info')
    return redirect(url_for('admin.skills'))


@admin_bp.route('/applications')
@role_required('ADMIN')
def applications():
    status = request.args.get('status', '').strip()
    query = Application.query.order_by(Application.applied_at.desc())
    if status:
        query = query.filter(Application.status == ApplicationStatus(status))
    pagination = paginate_query(query, per_page=8)
    return render_template('admin/applications.html', applications=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/cvs')
@role_required('ADMIN')
def cvs():
    query = CV.query.order_by(CV.created_at.desc())
    pagination = paginate_query(query, per_page=8)
    return render_template('admin/cvs.html', cvs=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/activities')
@role_required('ADMIN')
def activities():
    query = SystemActivity.query.order_by(SystemActivity.created_at.desc())
    pagination = paginate_query(query, per_page=12)
    return render_template('admin/activities.html', activities=pagination.items, stats=build_stats(), pagination=build_pagination_meta(pagination))


@admin_bp.route('/content', methods=['GET', 'POST'])
@role_required('ADMIN')
def content():
    ensure_site_content()
    items = SiteContent.query.order_by(SiteContent.key.asc()).all()
    if request.method == 'POST':
        for item in items:
            item.value = request.form.get(item.key, '').strip()
        log_activity('Cập nhật nội dung website', 'SiteContent', 'Admin cập nhật nội dung hiển thị trang chủ.')
        db.session.commit()
        flash('Đã lưu nội dung hiển thị trên website.', 'success')
        return redirect(url_for('admin.content'))
    return render_template('admin/content.html', items=items, stats=build_stats())
