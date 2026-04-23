from datetime import datetime, date
from enum import Enum
from werkzeug.security import generate_password_hash, check_password_hash
from . import db


class UserRole(str, Enum):
    ADMIN = 'ADMIN'
    CANDIDATE = 'CANDIDATE'
    EMPLOYER = 'EMPLOYER'


class JobStatus(str, Enum):
    DRAFT = 'DRAFT'
    OPEN = 'OPEN'
    CLOSED = 'CLOSED'
    HIDDEN = 'HIDDEN'


class ApplicationStatus(str, Enum):
    SUBMITTED = 'SUBMITTED'
    REVIEWING = 'REVIEWING'
    SHORTLISTED = 'SHORTLISTED'
    INTERVIEW = 'INTERVIEW'
    ACCEPTED = 'ACCEPTED'
    REJECTED = 'REJECTED'
    CANCELED = 'CANCELED'


candidate_skill = db.Table(
    'candidate_skill_link',
    db.Column('candidate_id', db.Integer, db.ForeignKey('candidate_profile.id'), primary_key=True),
    db.Column('skill_id', db.Integer, db.ForeignKey('skill.id'), primary_key=True),
)


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class User(db.Model, TimestampMixin):
    __tablename__ = 'user'

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20))
    role = db.Column(db.Enum(UserRole), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    last_login_at = db.Column(db.DateTime)

    candidate_profile = db.relationship('CandidateProfile', back_populates='user', uselist=False, cascade='all, delete-orphan')
    employer_profile = db.relationship('EmployerProfile', back_populates='user', uselist=False, cascade='all, delete-orphan')
    notifications = db.relationship('Notification', back_populates='user', cascade='all, delete-orphan', order_by='Notification.created_at.desc()')
    activities = db.relationship('SystemActivity', back_populates='actor', foreign_keys='SystemActivity.actor_user_id')

    def set_password(self, raw_password):
        self.password = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password, raw_password)


class CandidateProfile(db.Model, TimestampMixin):
    __tablename__ = 'candidate_profile'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    birthday = db.Column(db.Date)
    gender = db.Column(db.String(20))
    address = db.Column(db.String(255))
    headline = db.Column(db.String(160))
    desired_position = db.Column(db.String(150))
    preferred_location = db.Column(db.String(120))
    preferred_job_type = db.Column(db.String(50))
    expected_salary_min = db.Column(db.Float)
    career_objective = db.Column(db.Text)
    experience = db.Column(db.Text)
    education = db.Column(db.Text)

    user = db.relationship('User', back_populates='candidate_profile')
    cvs = db.relationship('CV', back_populates='candidate', cascade='all, delete-orphan', order_by='CV.created_at.desc()')
    applications = db.relationship('Application', back_populates='candidate', cascade='all, delete-orphan', order_by='Application.applied_at.desc()')
    saved_jobs = db.relationship('SavedJob', back_populates='candidate', cascade='all, delete-orphan')
    recommendations = db.relationship('JobRecommendation', back_populates='candidate', cascade='all, delete-orphan', order_by='JobRecommendation.match_score.desc()')
    skills = db.relationship('Skill', secondary=candidate_skill, back_populates='candidates')


class EmployerProfile(db.Model, TimestampMixin):
    __tablename__ = 'employer_profile'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    company_name = db.Column(db.String(150), nullable=False)
    company_email = db.Column(db.String(120), nullable=False)
    company_phone = db.Column(db.String(20))
    company_address = db.Column(db.String(255))
    company_description = db.Column(db.Text)
    website = db.Column(db.String(255))
    is_verified = db.Column(db.Boolean, default=False)

    user = db.relationship('User', back_populates='employer_profile')
    job_posts = db.relationship('JobPost', back_populates='employer', cascade='all, delete-orphan', order_by='JobPost.created_at.desc()')


class JobCategory(db.Model, TimestampMixin):
    __tablename__ = 'job_category'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)

    jobs = db.relationship('JobPost', back_populates='category')


class JobPost(db.Model, TimestampMixin):
    __tablename__ = 'job_post'

    id = db.Column(db.Integer, primary_key=True)
    employer_id = db.Column(db.Integer, db.ForeignKey('employer_profile.id'), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('job_category.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    requirement = db.Column(db.Text, nullable=False)
    salary_min = db.Column(db.Float)
    salary_max = db.Column(db.Float)
    location = db.Column(db.String(120), nullable=False)
    job_type = db.Column(db.String(50), nullable=False)
    experience_level = db.Column(db.String(50))
    quantity = db.Column(db.Integer, default=1)
    deadline = db.Column(db.Date, nullable=False)
    status = db.Column(db.Enum(JobStatus), default=JobStatus.OPEN, nullable=False)
    admin_note = db.Column(db.String(255))
    is_featured = db.Column(db.Boolean, default=False)

    employer = db.relationship('EmployerProfile', back_populates='job_posts')
    category = db.relationship('JobCategory', back_populates='jobs')
    applications = db.relationship('Application', back_populates='job', cascade='all, delete-orphan', order_by='Application.applied_at.desc()')
    saved_by = db.relationship('SavedJob', back_populates='job', cascade='all, delete-orphan')
    recommendations = db.relationship('JobRecommendation', back_populates='job', cascade='all, delete-orphan')

    @property
    def is_expired(self):
        return self.deadline < date.today()


class Skill(db.Model, TimestampMixin):
    __tablename__ = 'skill'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)

    candidates = db.relationship('CandidateProfile', secondary=candidate_skill, back_populates='skills')


class CV(db.Model, TimestampMixin):
    __tablename__ = 'cv'

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidate_profile.id'), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    file_path = db.Column(db.String(255), nullable=False)
    skills = db.Column(db.Text)
    experience_summary = db.Column(db.Text)
    education_summary = db.Column(db.Text)

    candidate = db.relationship('CandidateProfile', back_populates='cvs')
    extraction = db.relationship('CVExtraction', back_populates='cv', uselist=False, cascade='all, delete-orphan')
    applications = db.relationship('Application', back_populates='cv')


class CVExtraction(db.Model):
    __tablename__ = 'cv_extraction'

    id = db.Column(db.Integer, primary_key=True)
    cv_id = db.Column(db.Integer, db.ForeignKey('cv.id'), unique=True, nullable=False)
    extracted_name = db.Column(db.String(120))
    extracted_email = db.Column(db.String(120))
    extracted_phone = db.Column(db.String(20))
    extracted_skills = db.Column(db.Text)
    extracted_education = db.Column(db.Text)
    extracted_experience = db.Column(db.Text)
    extracted_objective = db.Column(db.Text)
    raw_text = db.Column(db.Text)
    processed_at = db.Column(db.DateTime, default=datetime.utcnow)

    cv = db.relationship('CV', back_populates='extraction')


class Application(db.Model):
    __tablename__ = 'application'

    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('job_post.id'), nullable=False)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidate_profile.id'), nullable=False)
    cv_id = db.Column(db.Integer, db.ForeignKey('cv.id'), nullable=False)
    cover_letter = db.Column(db.Text)
    recruiter_note = db.Column(db.Text)
    status = db.Column(db.Enum(ApplicationStatus), default=ApplicationStatus.SUBMITTED, nullable=False)
    applied_at = db.Column(db.DateTime, default=datetime.utcnow)
    match_score = db.Column(db.Float, default=0)

    job = db.relationship('JobPost', back_populates='applications')
    candidate = db.relationship('CandidateProfile', back_populates='applications')
    cv = db.relationship('CV', back_populates='applications')

    __table_args__ = (
        db.UniqueConstraint('job_id', 'candidate_id', name='uq_application_job_candidate'),
    )


class SavedJob(db.Model):
    __tablename__ = 'saved_job'

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidate_profile.id'), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey('job_post.id'), nullable=False)
    saved_at = db.Column(db.DateTime, default=datetime.utcnow)

    candidate = db.relationship('CandidateProfile', back_populates='saved_jobs')
    job = db.relationship('JobPost', back_populates='saved_by')

    __table_args__ = (
        db.UniqueConstraint('candidate_id', 'job_id', name='uq_saved_job_candidate_job'),
    )


class JobRecommendation(db.Model):
    __tablename__ = 'job_recommendation'

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidate_profile.id'), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey('job_post.id'), nullable=False)
    match_score = db.Column(db.Float, default=0)
    skill_score = db.Column(db.Float, default=0)
    title_score = db.Column(db.Float, default=0)
    location_score = db.Column(db.Float, default=0)
    salary_score = db.Column(db.Float, default=0)
    experience_score = db.Column(db.Float, default=0)
    job_type_score = db.Column(db.Float, default=0)
    reason = db.Column(db.Text)
    model_version = db.Column(db.String(50), default='matching_v5')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    candidate = db.relationship('CandidateProfile', back_populates='recommendations')
    job = db.relationship('JobPost', back_populates='recommendations')


class Notification(db.Model, TimestampMixin):
    __tablename__ = 'notification'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    message = db.Column(db.Text, nullable=False)
    link = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, default=False)

    user = db.relationship('User', back_populates='notifications')


class SiteContent(db.Model, TimestampMixin):
    __tablename__ = 'site_content'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(120), unique=True, nullable=False)
    title = db.Column(db.String(180), nullable=False)
    value = db.Column(db.Text, nullable=False)


class SystemActivity(db.Model):
    __tablename__ = 'system_activity'

    id = db.Column(db.Integer, primary_key=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(120), nullable=False)
    target_type = db.Column(db.String(80), nullable=False)
    target_id = db.Column(db.Integer)
    description = db.Column(db.Text, nullable=False)
    ip_address = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    actor = db.relationship('User', back_populates='activities', foreign_keys=[actor_user_id])
