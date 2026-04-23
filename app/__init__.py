import os
from dotenv import load_dotenv
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

db = SQLAlchemy()


def create_app():
    app = Flask(__name__, instance_relative_config=False)

    secret_key = os.getenv('SECRET_KEY', 'dev_secret_key')
    mysql_host = os.getenv('MYSQL_HOST')
    mysql_port = os.getenv('MYSQL_PORT', '3306')
    mysql_user = os.getenv('MYSQL_USER')
    mysql_password = os.getenv('MYSQL_PASSWORD', '')
    mysql_db = os.getenv('MYSQL_DB')

    if mysql_host and mysql_user and mysql_db:
        database_uri = f"mysql+pymysql://{mysql_user}:{mysql_password}@{mysql_host}:{mysql_port}/{mysql_db}?charset=utf8mb4"
    else:
        database_uri = 'sqlite:///job_portal.db'

    upload_folder = os.path.join(app.root_path, 'uploads')
    os.makedirs(upload_folder, exist_ok=True)
    os.makedirs(os.path.join(upload_folder, 'cv'), exist_ok=True)

    app.config.update(
        SECRET_KEY=secret_key,
        SQLALCHEMY_DATABASE_URI=database_uri,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        UPLOAD_FOLDER=upload_folder,
        MAX_CONTENT_LENGTH=int(os.getenv('MAX_CONTENT_LENGTH', 5 * 1024 * 1024)),
    )

    db.init_app(app)

    from . import models  # noqa
    from .auth import auth_bp
    from .main import main_bp
    from .candidate import candidate_bp
    from .employer import employer_bp
    from .admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(candidate_bp)
    app.register_blueprint(employer_bp)
    app.register_blueprint(admin_bp)

    with app.app_context():
        db.create_all()
        from .services import ensure_site_content
        ensure_site_content()

    @app.context_processor
    def inject_globals():
        from .utils import (
            current_user,
            salary_label,
            role_label,
            job_status_label,
            application_status_label,
            job_status_badge,
            application_status_badge,
            query_without_page,
            get_notification_count,
        )
        from .services import get_site_content
        user = current_user()
        return {
            'current_user': user,
            'salary_label': salary_label,
            'role_label': role_label,
            'job_status_label': job_status_label,
            'application_status_label': application_status_label,
            'job_status_badge': job_status_badge,
            'application_status_badge': application_status_badge,
            'ApplicationStatus': models.ApplicationStatus,
            'JobStatus': models.JobStatus,
            'query_without_page': query_without_page,
            'unread_notification_count': get_notification_count(user),
            'site_content': get_site_content(),
        }

    return app
