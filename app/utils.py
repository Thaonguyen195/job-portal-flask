import math
import os
import random
import uuid
from functools import wraps
from flask import session, redirect, url_for, flash, request, current_app
from werkzeug.utils import secure_filename
from .models import User, SystemActivity
from . import db

ALLOWED_CV_EXTENSIONS = {'pdf', 'doc', 'docx'}

ROLE_LABELS = {
    'ADMIN': 'Quản trị viên',
    'CANDIDATE': 'Ứng viên',
    'EMPLOYER': 'Nhà tuyển dụng',
}

JOB_STATUS_LABELS = {
    'DRAFT': 'Nháp',
    'OPEN': 'Đang tuyển',
    'CLOSED': 'Đã đóng',
    'HIDDEN': 'Bị ẩn',
}

APPLICATION_STATUS_LABELS = {
    'SUBMITTED': 'Đã nộp',
    'REVIEWING': 'Đang xem xét',
    'SHORTLISTED': 'Vào vòng tiếp theo',
    'INTERVIEW': 'Mời phỏng vấn',
    'ACCEPTED': 'Đạt',
    'REJECTED': 'Không phù hợp',
    'CANCELED': 'Đã hủy',
}

APPLICATION_STATUS_BADGE = {
    'SUBMITTED': 'blue',
    'REVIEWING': 'yellow',
    'SHORTLISTED': 'green',
    'INTERVIEW': 'blue',
    'ACCEPTED': 'green',
    'REJECTED': 'red',
    'CANCELED': 'gray',
}

JOB_STATUS_BADGE = {
    'DRAFT': 'yellow',
    'OPEN': 'green',
    'CLOSED': 'gray',
    'HIDDEN': 'red',
}


def current_user():
    user_id = session.get('user_id')
    if not user_id:
        return None
    return User.query.get(user_id)



def login_user(user):
    session['user_id'] = user.id
    session['role'] = user.role.value



def logout_user():
    session.clear()


def generate_login_captcha():
    charset = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    return ''.join(random.choice(charset) for _ in range(5))


def validate_login_captcha(user_answer, original_captcha):
    expected_answer = str(original_captcha or '').strip().upper()
    provided_answer = str(user_answer or '').strip().upper()
    return bool(expected_answer) and provided_answer == expected_answer



def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                flash('Bạn cần đăng nhập trước.', 'warning')
                return redirect(url_for('auth.login', next=request.path))
            if user.role.value not in roles:
                flash('Bạn không có quyền truy cập chức năng này.', 'danger')
                return redirect(url_for('main.home'))
            if not user.is_active and user.role.value != 'ADMIN':
                flash('Tài khoản của bạn đang tạm khóa.', 'danger')
                return redirect(url_for('auth.logout'))
            return view(*args, **kwargs)
        return wrapped
    return decorator



def allowed_cv_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_CV_EXTENSIONS



def save_uploaded_cv(file_storage):
    if not file_storage or file_storage.filename == '':
        return None
    if not allowed_cv_file(file_storage.filename):
        raise ValueError('Chỉ chấp nhận file PDF, DOC hoặc DOCX.')

    ext = file_storage.filename.rsplit('.', 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'cv', secure_filename(filename))
    file_storage.save(file_path)
    return f"cv/{filename}"



def delete_uploaded_file(relative_path):
    if not relative_path:
        return
    full_path = os.path.join(current_app.config['UPLOAD_FOLDER'], relative_path)
    if os.path.exists(full_path):
        os.remove(full_path)



def salary_label(job):
    if job.salary_min and job.salary_max:
        return f"{int(job.salary_min):,} - {int(job.salary_max):,} VNĐ"
    if job.salary_min:
        return f"Từ {int(job.salary_min):,} VNĐ"
    if job.salary_max:
        return f"Đến {int(job.salary_max):,} VNĐ"
    return 'Thỏa thuận'



def role_label(role_value):
    return ROLE_LABELS.get(role_value, role_value)



def job_status_label(status_value):
    return JOB_STATUS_LABELS.get(status_value, status_value)



def application_status_label(status_value):
    return APPLICATION_STATUS_LABELS.get(status_value, status_value)



def job_status_badge(status_value):
    return JOB_STATUS_BADGE.get(status_value, 'gray')



def application_status_badge(status_value):
    return APPLICATION_STATUS_BADGE.get(status_value, 'gray')



def paginate_query(query, per_page=8):
    page = request.args.get('page', 1, type=int)
    return query.paginate(page=page, per_page=per_page, error_out=False)



def build_pagination_meta(pagination, window=2):
    start = max(1, pagination.page - window)
    end = min(pagination.pages, pagination.page + window)
    pages = list(range(start, end + 1)) if pagination.pages else [1]
    return {
        'page': pagination.page,
        'pages': pagination.pages,
        'has_prev': pagination.has_prev,
        'has_next': pagination.has_next,
        'prev_num': pagination.prev_num,
        'next_num': pagination.next_num,
        'items': pagination.items,
        'total': pagination.total,
        'pages_list': pages,
    }



def query_without_page(args=None):
    args = args or request.args
    cleaned = {}
    for key, value in args.items():
        if key == 'page':
            continue
        if value is None or value == '':
            continue
        cleaned[key] = value
    return cleaned



def get_notification_count(user):
    if not user:
        return 0
    return sum(1 for item in user.notifications if not item.is_read)



def log_activity(action, target_type, description, target_id=None, actor=None):
    activity = SystemActivity(
        actor_user_id=actor.id if actor else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        description=description,
        ip_address=request.remote_addr if request else None,
    )
    db.session.add(activity)



def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
