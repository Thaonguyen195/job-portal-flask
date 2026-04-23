from datetime import date, timedelta
import os
from docx import Document
from app import create_app, db
from app.models import (
    User, UserRole, CandidateProfile, EmployerProfile, JobCategory,
    Skill, JobPost, JobStatus, CV, Application, ApplicationStatus, SavedJob,
    SiteContent, Notification
)
from app.services import extract_cv_info, ensure_site_content
from app.utils import log_activity

app = create_app()


def create_user(email, full_name, role, password='123456', phone='0900000000'):
    user = User(email=email, full_name=full_name, role=role, phone=phone, is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user



def make_docx(upload_root, filename, paragraphs):
    full_path = os.path.join(upload_root, 'cv', filename)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    doc = Document()
    for line in paragraphs:
        doc.add_paragraph(line)
    doc.save(full_path)
    return f'cv/{filename}'


with app.app_context():
    db.drop_all()
    db.create_all()
    ensure_site_content()

    categories = [
        JobCategory(name='Công nghệ thông tin', description='Phần mềm, dữ liệu, hạ tầng, kiểm thử'),
        JobCategory(name='Kinh doanh', description='Kinh doanh, phát triển thị trường, tư vấn'),
        JobCategory(name='Marketing', description='Digital marketing, thương hiệu, nội dung'),
        JobCategory(name='Thiết kế', description='UI UX, thiết kế đồ họa, sáng tạo nội dung'),
        JobCategory(name='Nhân sự', description='Tuyển dụng, C&B, đào tạo và phát triển'),
    ]
    db.session.add_all(categories)

    skill_names = ['Python', 'Flask', 'MySQL', 'Java', 'HTML', 'CSS', 'JavaScript', 'Communication', 'Git', 'Docker', 'React', 'Figma', 'SEO', 'Content', 'Sales', 'English', 'Recruitment', 'Testing', 'Linux']
    for name in skill_names:
        db.session.add(Skill(name=name))
    db.session.flush()

    admin = create_user('admin@example.com', 'Quản trị viên hệ thống', UserRole.ADMIN)

    candidate_user = create_user('candidate@example.com', 'Nguyễn Văn Minh', UserRole.CANDIDATE, phone='0912345678')
    candidate_profile = CandidateProfile(
        user_id=candidate_user.id,
        gender='Nam',
        address='TP. Hồ Chí Minh',
        headline='Backend Developer | Python | Flask',
        desired_position='Backend Developer',
        preferred_location='TP. Hồ Chí Minh',
        preferred_job_type='Full-time',
        expected_salary_min=12000000,
        career_objective='Tìm môi trường có quy trình phát triển sản phẩm rõ ràng để phát triển sâu về backend và kiến trúc hệ thống.',
        experience='2 năm làm việc với Python, Flask, MySQL, REST API và Docker.',
        education='Cử nhân Công nghệ thông tin',
    )
    db.session.add(candidate_profile)
    db.session.flush()
    candidate_profile.skills = Skill.query.filter(Skill.name.in_(['Python', 'Flask', 'MySQL', 'Git', 'Docker'])).all()

    candidate_user_2 = create_user('designer@example.com', 'Trần Thu Hà', UserRole.CANDIDATE, phone='0901234567')
    candidate_profile_2 = CandidateProfile(
        user_id=candidate_user_2.id,
        gender='Nữ',
        address='Đà Nẵng',
        headline='UI UX Designer | Figma',
        desired_position='UI UX Designer',
        preferred_location='Đà Nẵng',
        preferred_job_type='Hybrid',
        expected_salary_min=14000000,
        career_objective='Tìm vị trí thiết kế sản phẩm số có cơ hội phối hợp chặt với team product và engineering.',
        experience='3 năm làm UI UX cho website, mobile app và dashboard quản trị.',
        education='Cử nhân Thiết kế đồ họa',
    )
    db.session.add(candidate_profile_2)
    db.session.flush()
    candidate_profile_2.skills = Skill.query.filter(Skill.name.in_(['Figma', 'HTML', 'CSS', 'Communication'])).all()

    employer_user = create_user('employer@example.com', 'Đại diện Công ty ABC Tech', UserRole.EMPLOYER, phone='0988888888')
    employer_profile = EmployerProfile(
        user_id=employer_user.id,
        company_name='Công ty ABC Tech',
        company_email='hr@abctech.vn',
        company_phone='0988888888',
        company_address='Quận 1, TP. Hồ Chí Minh',
        company_description='Doanh nghiệp phát triển phần mềm quản trị và nền tảng trực tuyến cho khách hàng doanh nghiệp.',
        website='https://abctech.vn',
        is_verified=True,
    )
    db.session.add(employer_profile)
    db.session.flush()

    employer_user_2 = create_user('employer2@example.com', 'Đại diện Green Media', UserRole.EMPLOYER, phone='0977777777')
    employer_profile_2 = EmployerProfile(
        user_id=employer_user_2.id,
        company_name='Green Media',
        company_email='talent@greenmedia.vn',
        company_phone='0977777777',
        company_address='Hải Châu, Đà Nẵng',
        company_description='Doanh nghiệp truyền thông số tập trung vào performance marketing và nội dung sáng tạo.',
        website='https://greenmedia.vn',
        is_verified=True,
    )
    db.session.add(employer_profile_2)
    db.session.flush()

    jobs = [
        JobPost(
            employer_id=employer_profile.id,
            category_id=categories[0].id,
            title='Backend Developer Python Flask',
            description='Phát triển API, tối ưu cơ sở dữ liệu MySQL, triển khai module nội bộ và phối hợp với frontend để hoàn thiện tính năng.',
            requirement='Có kinh nghiệm với Python, Flask, MySQL, Git, Docker. Hiểu REST API và quy trình phát triển phần mềm.',
            salary_min=12000000,
            salary_max=18000000,
            location='TP. Hồ Chí Minh',
            job_type='Full-time',
            experience_level='Junior',
            quantity=2,
            deadline=date.today() + timedelta(days=25),
            status=JobStatus.OPEN,
            is_featured=True,
        ),
        JobPost(
            employer_id=employer_profile.id,
            category_id=categories[0].id,
            title='Thực tập sinh Python Flask',
            description='Tham gia xây dựng module quản trị, viết API cơ bản và hỗ trợ kiểm thử hệ thống.',
            requirement='Biết Python, Flask cơ bản, SQL và Git. Có tinh thần học hỏi và chủ động.',
            salary_min=3000000,
            salary_max=5000000,
            location='TP. Hồ Chí Minh',
            job_type='Internship',
            experience_level='Intern',
            quantity=2,
            deadline=date.today() + timedelta(days=20),
            status=JobStatus.OPEN,
        ),
        JobPost(
            employer_id=employer_profile.id,
            category_id=categories[3].id,
            title='UI UX Designer',
            description='Thiết kế wireframe, prototype và giao diện cho website tuyển dụng, landing page và dashboard quản trị.',
            requirement='Sử dụng tốt Figma, có tư duy UX, biết phối hợp với developer và product.',
            salary_min=14000000,
            salary_max=20000000,
            location='Đà Nẵng',
            job_type='Hybrid',
            experience_level='Middle',
            quantity=1,
            deadline=date.today() + timedelta(days=30),
            status=JobStatus.OPEN,
        ),
        JobPost(
            employer_id=employer_profile.id,
            category_id=categories[1].id,
            title='Nhân viên kinh doanh giải pháp phần mềm',
            description='Tìm kiếm khách hàng mới, tư vấn giải pháp phần mềm và chăm sóc khách hàng doanh nghiệp.',
            requirement='Kỹ năng giao tiếp tốt, chủ động, có kinh nghiệm sales B2B là lợi thế.',
            salary_min=9000000,
            salary_max=18000000,
            location='TP. Hồ Chí Minh',
            job_type='Full-time',
            experience_level='Junior',
            quantity=3,
            deadline=date.today() + timedelta(days=18),
            status=JobStatus.DRAFT,
        ),
        JobPost(
            employer_id=employer_profile_2.id,
            category_id=categories[2].id,
            title='Content Marketing Executive',
            description='Lập kế hoạch nội dung, viết bài chuẩn SEO và triển khai chiến dịch truyền thông số.',
            requirement='Biết viết nội dung, có tư duy SEO, ưu tiên ứng viên có kinh nghiệm social media.',
            salary_min=10000000,
            salary_max=15000000,
            location='Đà Nẵng',
            job_type='Full-time',
            experience_level='Junior',
            quantity=2,
            deadline=date.today() + timedelta(days=22),
            status=JobStatus.OPEN,
        ),
    ]
    db.session.add_all(jobs)
    db.session.flush()

    upload_root = app.config['UPLOAD_FOLDER']
    cv1 = CV(
        candidate_id=candidate_profile.id,
        title='CV Backend Developer',
        file_path=make_docx(upload_root, 'candidate_backend.docx', [
            'Nguyễn Văn Minh', 'candidate@example.com', '0912345678',
            'Python, Flask, MySQL, Docker, Git',
            '2 năm kinh nghiệm phát triển backend với Flask và MySQL.'
        ]),
        skills='Python, Flask, MySQL, Git, Docker',
        experience_summary='2 năm làm dự án backend với Flask, tối ưu API và cơ sở dữ liệu.',
        education_summary='Cử nhân Công nghệ thông tin',
    )
    cv2 = CV(
        candidate_id=candidate_profile_2.id,
        title='CV UI UX Designer',
        file_path=make_docx(upload_root, 'designer_uiux.docx', [
            'Trần Thu Hà', 'designer@example.com', '0901234567',
            'Figma, UI UX, HTML, CSS, Communication',
            '3 năm kinh nghiệm thiết kế giao diện web và mobile.'
        ]),
        skills='Figma, HTML, CSS, Communication',
        experience_summary='3 năm thiết kế giao diện sản phẩm số.',
        education_summary='Cử nhân Thiết kế đồ họa',
    )
    db.session.add_all([cv1, cv2])
    db.session.flush()
    extract_cv_info(cv1, upload_root)
    extract_cv_info(cv2, upload_root)

    db.session.add_all([
        SavedJob(candidate_id=candidate_profile.id, job_id=jobs[0].id),
        SavedJob(candidate_id=candidate_profile.id, job_id=jobs[2].id),
    ])

    db.session.add_all([
        Application(job_id=jobs[0].id, candidate_id=candidate_profile.id, cv_id=cv1.id, cover_letter='Tôi đã có kinh nghiệm xây dựng API Flask và mong muốn phát triển sâu hơn ở mảng backend.', status=ApplicationStatus.SUBMITTED, match_score=88),
        Application(job_id=jobs[2].id, candidate_id=candidate_profile_2.id, cv_id=cv2.id, cover_letter='Tôi có kinh nghiệm thiết kế dashboard và website tuyển dụng.', status=ApplicationStatus.REVIEWING, match_score=91),
    ])

    db.session.add_all([
        Notification(user_id=candidate_user.id, title='Hoàn thiện hồ sơ cá nhân', message='Hãy cập nhật đầy đủ hồ sơ và CV để hệ thống gợi ý việc làm chính xác hơn.'),
        Notification(user_id=employer_user.id, title='Doanh nghiệp đã được xác thực', message='Bạn đã có thể đăng tin tuyển dụng và quản lý hồ sơ ứng viên.'),
    ])

    for item in SiteContent.query.all():
        if item.key == 'home.hero_title':
            item.value = 'Tìm việc phù hợp, tuyển đúng người, quản lý quy trình tuyển dụng rõ ràng.'
        elif item.key == 'home.hero_subtitle':
            item.value = 'TalentHub hỗ trợ đầy đủ cho khách truy cập, ứng viên, nhà tuyển dụng và quản trị viên trên cùng một hệ thống.'

    db.session.commit()
    print('Seed dữ liệu thành công.')
    print('Admin: admin@example.com / 123456')
    print('Candidate: candidate@example.com / 123456')
    print('Employer: employer@example.com / 123456')
