from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy.exc import IntegrityError
from . import db
from .models import User, UserRole, CandidateProfile, EmployerProfile
from .utils import (
    current_user,
    login_user,
    logout_user,
    log_activity,
    generate_login_captcha,
    validate_login_captcha,
)
from .services import notify_user

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user():
        return redirect(url_for('main.home'))

    if request.method == 'POST':
        role = request.form.get('role')
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        company_name = request.form.get('company_name', '').strip()
        company_address = request.form.get('company_address', '').strip()

        if not all([role, full_name, email, password]):
            flash('Vui lòng nhập đầy đủ các trường bắt buộc.', 'danger')
            return render_template('auth/register.html')

        if User.query.filter_by(email=email).first():
            flash('Email này đã được sử dụng.', 'danger')
            return render_template('auth/register.html')

        user = User(full_name=full_name, email=email, phone=phone, role=UserRole(role))
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        if role == UserRole.CANDIDATE.value:
            db.session.add(CandidateProfile(user_id=user.id, headline='Ứng viên đang hoàn thiện hồ sơ'))
        elif role == UserRole.EMPLOYER.value:
            db.session.add(EmployerProfile(
                user_id=user.id,
                company_name=company_name or full_name,
                company_email=email,
                company_phone=phone,
                company_address=company_address,
                company_description='Doanh nghiệp mới tạo tài khoản, đang cập nhật hồ sơ.',
                is_verified=False,
            ))

        notify_user(user, 'Chào mừng đến với CareerHub', 'Tài khoản của bạn đã được tạo thành công. Hãy cập nhật hồ sơ để bắt đầu sử dụng đầy đủ các tính năng của hệ thống.')
        log_activity('Đăng ký tài khoản', 'User', f'Tài khoản {email} đã được tạo.', user.id, user)
        db.session.commit()
        flash('Đăng ký thành công. Bạn có thể đăng nhập ngay bây giờ.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(url_for('main.home'))

    captcha_question = generate_login_captcha()

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        captcha_answer = request.form.get('captcha_answer', '')
        captcha_original = request.form.get('captcha_original', '')

        if not validate_login_captcha(captcha_answer, captcha_original):
            flash('Mã CAPTCHA ký tự chưa đúng. Vui lòng thử lại.', 'danger')
            return render_template('auth/login.html', captcha_question=generate_login_captcha(), login_email=email)

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash('Email hoặc mật khẩu chưa đúng.', 'danger')
            return render_template('auth/login.html', captcha_question=generate_login_captcha(), login_email=email)
        if not user.is_active and user.role != UserRole.ADMIN:
            flash('Tài khoản của bạn đang tạm khóa. Vui lòng liên hệ quản trị viên.', 'danger')
            return render_template('auth/login.html', captcha_question=generate_login_captcha(), login_email=email)

        login_user(user)
        user.last_login_at = datetime.utcnow()
        log_activity('Đăng nhập', 'User', f'{user.email} đăng nhập vào website.', user.id, user)
        db.session.commit()

        next_url = request.args.get('next') or request.form.get('next')
        if next_url:
            return redirect(next_url)
        if user.role == UserRole.ADMIN:
            return redirect(url_for('admin.dashboard'))
        if user.role == UserRole.EMPLOYER:
            return redirect(url_for('employer.dashboard'))
        return redirect(url_for('candidate.dashboard'))

    return render_template('auth/login.html', captcha_question=captcha_question)


@auth_bp.route('/logout')
def logout():
    user = current_user()
    if user:
        log_activity('Đăng xuất', 'User', f'{user.email} đăng xuất.', user.id, user)
        db.session.commit()
    logout_user()
    flash('Bạn đã đăng xuất.', 'info')
    return redirect(url_for('main.home'))
