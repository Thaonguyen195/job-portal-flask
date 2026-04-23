from datetime import date
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_from_directory, abort, current_app
from sqlalchemy import or_
from .models import JobPost, JobCategory, JobStatus, SavedJob, EmployerProfile, UserRole, CV, Application
from .utils import current_user, paginate_query, build_pagination_meta, log_activity
from .services import refresh_recommendations

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def home():
    open_jobs_query = JobPost.query.filter(JobPost.status == JobStatus.OPEN, JobPost.deadline >= date.today())

    latest_jobs = (
        open_jobs_query
        .order_by(JobPost.is_featured.desc(), JobPost.created_at.desc())
        .limit(9)
        .all()
    )
    featured_jobs = (
        open_jobs_query
        .filter(JobPost.is_featured.is_(True))
        .order_by(JobPost.created_at.desc())
        .limit(6)
        .all()
    )

    categories = JobCategory.query.order_by(JobCategory.name.asc()).all()
    open_jobs_count = open_jobs_query.count()
    verified_company_count = EmployerProfile.query.filter_by(is_verified=True).count()
    featured_companies = (
        EmployerProfile.query
        .filter_by(is_verified=True)
        .order_by(EmployerProfile.created_at.desc())
        .limit(6)
        .all()
    )

    open_jobs = open_jobs_query.all()
    category_count_map = {}
    for job in open_jobs:
        category_count_map[job.category_id] = category_count_map.get(job.category_id, 0) + 1

    category_cards = sorted(
        [
            {
                'id': category.id,
                'name': category.name,
                'description': category.description,
                'job_count': category_count_map.get(category.id, 0),
            }
            for category in categories
        ],
        key=lambda item: item['job_count'],
        reverse=True,
    )[:6]

    quick_keywords = []
    for item in category_cards:
        if item['job_count'] and item['name'] not in quick_keywords:
            quick_keywords.append(item['name'])
    for job in latest_jobs:
        short_title = (job.title or '').split('-')[0].strip()
        if short_title and short_title not in quick_keywords:
            quick_keywords.append(short_title)
        if len(quick_keywords) >= 8:
            break

    recommended_jobs = []
    user = current_user()
    if user and user.candidate_profile:
        recommendations = refresh_recommendations(user.candidate_profile)
        recommended_jobs = recommendations[:6]
    return render_template(
        'main/home.html',
        latest_jobs=latest_jobs,
        featured_jobs=featured_jobs,
        categories=categories,
        category_cards=category_cards,
        featured_companies=featured_companies,
        recommended_jobs=recommended_jobs,
        open_jobs_count=open_jobs_count,
        verified_company_count=verified_company_count,
        quick_keywords=quick_keywords,
    )


@main_bp.route('/jobs')
def jobs():
    keyword = request.args.get('keyword', '').strip()
    location = request.args.get('location', '').strip()
    category_id = request.args.get('category_id', type=int)
    job_type = request.args.get('job_type', '').strip()
    experience = request.args.get('experience', '').strip()
    salary = request.args.get('salary', type=int)
    sort = request.args.get('sort', 'newest')
    search_mode = request.args.get('search_mode', 'title').strip() or 'title'
    if search_mode not in {'title', 'company', 'all'}:
        search_mode = 'title'

    query = (
        JobPost.query
        .join(EmployerProfile, JobPost.employer_id == EmployerProfile.id)
        .filter(JobPost.status == JobStatus.OPEN, JobPost.deadline >= date.today())
    )

    if keyword:
        like = f"%{keyword}%"
        if search_mode == 'company':
            query = query.filter(EmployerProfile.company_name.ilike(like))
        elif search_mode == 'all':
            query = query.filter(
                or_(
                    JobPost.title.ilike(like),
                    JobPost.description.ilike(like),
                    JobPost.requirement.ilike(like),
                    JobPost.location.ilike(like),
                    EmployerProfile.company_name.ilike(like),
                )
            )
        else:
            query = query.filter(
                or_(
                    JobPost.title.ilike(like),
                    JobPost.description.ilike(like),
                    JobPost.requirement.ilike(like),
                    JobPost.location.ilike(like),
                )
            )
    if location:
        query = query.filter(JobPost.location.ilike(f"%{location}%"))
    if category_id:
        query = query.filter(JobPost.category_id == category_id)
    if job_type:
        query = query.filter(JobPost.job_type == job_type)
    if experience:
        query = query.filter(JobPost.experience_level == experience)
    if salary:
        query = query.filter(JobPost.salary_max >= salary)

    if sort == 'salary_asc':
        query = query.order_by(JobPost.salary_min.asc().nullslast(), JobPost.created_at.desc())
    elif sort == 'salary_desc':
        query = query.order_by(JobPost.salary_max.desc().nullslast(), JobPost.created_at.desc())
    else:
        query = query.order_by(JobPost.is_featured.desc(), JobPost.created_at.desc())

    pagination = paginate_query(query, per_page=6)
    categories = JobCategory.query.order_by(JobCategory.name.asc()).all()

    quick_keywords = []
    for category in categories[:6]:
        if category.name not in quick_keywords:
            quick_keywords.append(category.name)
    if not quick_keywords:
        quick_keywords = ['Python Developer', 'Kế toán', 'Marketing', 'UI UX', 'Java', 'Tester']

    return render_template(
        'main/jobs.html',
        jobs=pagination.items,
        categories=categories,
        pagination=build_pagination_meta(pagination),
        total=pagination.total,
        search_mode=search_mode,
        quick_keywords=quick_keywords,
    )


@main_bp.route('/jobs/<int:job_id>')
def job_detail(job_id):
    job = JobPost.query.get_or_404(job_id)
    if job.status == JobStatus.HIDDEN and (not current_user() or current_user().role != UserRole.ADMIN):
        abort(404)
    saved = False
    user = current_user()
    if user and user.candidate_profile:
        saved = SavedJob.query.filter_by(candidate_id=user.candidate_profile.id, job_id=job.id).first() is not None
    similar_jobs = (
        JobPost.query.filter(
            JobPost.id != job.id,
            JobPost.category_id == job.category_id,
            JobPost.status == JobStatus.OPEN,
            JobPost.deadline >= date.today(),
        )
        .order_by(JobPost.created_at.desc())
        .limit(3)
        .all()
    )
    return render_template('main/job_detail.html', job=job, today=date.today(), saved=saved, similar_jobs=similar_jobs)


@main_bp.route('/companies/<int:employer_id>')
def company_detail(employer_id):
    employer = EmployerProfile.query.get_or_404(employer_id)
    jobs = JobPost.query.filter_by(employer_id=employer.id, status=JobStatus.OPEN).order_by(JobPost.created_at.desc()).all()
    return render_template('main/company_detail.html', employer=employer, jobs=jobs)


@main_bp.route('/jobs/<int:job_id>/save', methods=['POST'])
def save_job(job_id):
    user = current_user()
    if not user or user.role.value != 'CANDIDATE':
        flash('Bạn cần đăng nhập tài khoản ứng viên để lưu việc làm.', 'warning')
        return redirect(url_for('auth.login', next=request.referrer or url_for('main.job_detail', job_id=job_id)))

    job = JobPost.query.get_or_404(job_id)
    profile = user.candidate_profile
    saved = SavedJob.query.filter_by(candidate_id=profile.id, job_id=job.id).first()
    if saved:
        from . import db
        db.session.delete(saved)
        flash('Đã bỏ lưu việc làm.', 'info')
        log_activity('Bỏ lưu việc làm', 'JobPost', f'{user.full_name} bỏ lưu tin {job.title}.', job.id, user)
    else:
        from . import db
        db.session.add(SavedJob(candidate_id=profile.id, job_id=job.id))
        flash('Đã lưu việc làm.', 'success')
        log_activity('Lưu việc làm', 'JobPost', f'{user.full_name} lưu tin {job.title}.', job.id, user)
    from . import db
    db.session.commit()
    return redirect(request.referrer or url_for('main.job_detail', job_id=job.id))


@main_bp.route('/recommendations')
def recommendations():
    user = current_user()
    if not user or user.role.value != 'CANDIDATE':
        flash('Bạn cần đăng nhập tài khoản ứng viên để xem việc làm dành cho bạn.', 'warning')
        return redirect(url_for('auth.login', next=url_for('main.recommendations')))
    profile = user.candidate_profile
    recommendations = refresh_recommendations(profile)
    return render_template('main/recommendations.html', recommendations=recommendations)


@main_bp.route('/uploads/<path:filename>')
def uploaded_file(filename):
    user = current_user()
    if not user:
        abort(403)

    relative = filename.replace('\\', '/').lstrip('/')
    cv = CV.query.filter_by(file_path=relative).first()
    if not cv:
        abort(404)

    if user.role == UserRole.ADMIN:
        return send_from_directory(current_app.config['UPLOAD_FOLDER'], relative)

    if user.role == UserRole.CANDIDATE and user.candidate_profile and cv.candidate_id == user.candidate_profile.id:
        return send_from_directory(current_app.config['UPLOAD_FOLDER'], relative)

    if user.role == UserRole.EMPLOYER and user.employer_profile:
        has_access = Application.query.join(JobPost).filter(
            Application.cv_id == cv.id,
            JobPost.employer_id == user.employer_profile.id,
        ).first() is not None
        if has_access:
            return send_from_directory(current_app.config['UPLOAD_FOLDER'], relative)

    abort(403)
