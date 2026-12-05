# app.py
"""Main Flask application for JobPilot AI MVP."""

from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_session import Session
from werkzeug.utils import secure_filename
import os
from sqlalchemy import create_engine, MetaData, Table, Column, Integer, Text, DateTime, func

from config import Config
from services.resume_parser import parse_resume
from services.analysis import analyze_resume  # New analysis service
from services.job_search import search_jobs
from services.matching import match_jobs, generate_cover_letter
from services.agent import run_agent

app = Flask(__name__)
app.config.from_object(Config)

app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_FILE_DIR'] = os.path.join(app.root_path, 'flask_session')
app.config['SESSION_PERMANENT'] = False
os.makedirs(app.config['SESSION_FILE_DIR'], exist_ok=True)
Session(app)

engine = create_engine(app.config['SQLALCHEMY_DATABASE_URI'])
metadata = MetaData()

agent_history = Table(
    'agent_history', metadata,
    Column('id', Integer, primary_key=True, autoincrement=True),
    Column('user_request', Text, nullable=False),
    Column('agent_response', Text),
    Column('created_at', DateTime, server_default=func.now())
)
metadata.create_all(engine)

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

@app.route('/')
def dashboard():
    return render_template('dashboard.html')

# Upload & Analyse CV
@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if request.method == 'POST':
        file = request.files.get('resume')
        if not file:
            flash('No file selected', 'danger')
            return redirect(request.url)
        # Validate filename
        if not file.filename or not file.filename.strip():
            flash('Please select a file.', 'danger')
            return redirect(request.url)
        # Reject empty file content (fallback if content_length unavailable)
        if not getattr(file, 'content_length', None):
            # Try to read a small chunk to test emptiness
            file.seek(0, os.SEEK_END)
            size = file.tell()
            file.seek(0)
            if size == 0:
                flash('The selected file is empty.', 'danger')
                return redirect(request.url)
        # Validate extension
        filename = secure_filename(file.filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in Config.ALLOWED_EXTENSIONS:
            flash(f'Unsupported file type: {ext}. Allowed: .pdf, .docx', 'danger')
            return redirect(request.url)
        # Unique filename
        import uuid, time, pathlib
        unique_name = f"{pathlib.Path(filename).stem}_{int(time.time())}_{uuid.uuid4().hex}{ext}"
        path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
        file.save(path)
        # Parse resume
        try:
            profile = parse_resume(path)
        except ValueError as ve:
            flash(str(ve), 'danger')
            try:
                os.remove(path)
            except Exception:
                pass
            return redirect(request.url)
        # AI analysis
        try:
            analysis = analyze_resume(profile["text"])
        except Exception as e:
            flash(f'AI analysis failed: {e}', 'danger')
            return redirect(request.url)
        # Store in session
        session.clear()
        session['profile'] = profile
        session['analysis'] = analysis
        flash('Resume uploaded and text extracted successfully.', 'success')
        return redirect(url_for('find_jobs'))
    return render_template('upload.html')

# Find Jobs
@app.route('/find_jobs', methods=['GET', 'POST'])
def find_jobs():
    if request.method == 'POST':
        country = request.form.get('country')
        city = request.form.get('city')
        domain = request.form.get('domain')
        level = request.form.get('level')
        work_type = request.form.get('work_type')
        jobs = search_jobs(country, city, domain, level, work_type)
        session['jobs'] = jobs
        return redirect(url_for('matched_jobs'))
    return render_template('find_jobs.html')

# Matched Jobs
# Matched Jobs
@app.route('/matched_jobs')
def matched_jobs():
    profile = session.get('analysis', {})
    jobs = session.get('jobs', [])
    matches = match_jobs(profile, jobs)
    fallback_results = False

    if jobs and (not matches or all(float(job.get('score') or 0) == 0 for job in matches)):
        matches = jobs[:20]
        fallback_results = True
        for job in matches:
            job['score'] = None
            job['matched_skills'] = []
            job['missing_skills'] = []

    return render_template(
        'matched_jobs.html',
        matches=matches,
        fallback_results=fallback_results
    )


# Save a job to the user's session
@app.route('/save_job', methods=['POST'])
def save_job():
    jobs = session.get('jobs', [])
    job_id = request.form.get('job_id', '')
    job_url = request.form.get('job_url', '')

    selected_job = next(
        (job for job in jobs
         if (job_id and str(job.get('id')) == job_id)
         or (job_url and job_url in (job.get('url'), job.get('apply_url')))),
        None
    )

    if selected_job:
        saved = session.get('saved_jobs', [])
        key = selected_job.get('url') or selected_job.get('apply_url') or selected_job.get('id')
        existing = {
            job.get('url') or job.get('apply_url') or job.get('id')
            for job in saved
        }
        if key not in existing:
            saved.append(selected_job)
            session['saved_jobs'] = saved
            session.modified = True
            flash('Job saved successfully!', 'success')
        else:
            flash('This job is already saved.', 'info')
    else:
        flash('Job could not be found. Search for jobs again.', 'danger')

    return redirect(url_for('matched_jobs'))


@app.route('/saved_jobs')
def saved_jobs():
    return render_template('saved_jobs.html', jobs=session.get('saved_jobs', []))


# Cover Letter Generator
@app.route('/cover_letter', methods=['GET', 'POST'])
def cover_letter():
    if request.method == 'POST':
        job_id = request.form.get('job_id')
        profile = session.get('analysis', {})
        jobs = session.get('jobs', [])

        selected_job = next(
            (job for job in jobs if str(job.get('id')) == str(job_id)),
            None
        )

        if not selected_job:
            return render_template(
                'cover_letter.html',
                cover="Selected job not found.", jobs=jobs
            )

        cover = generate_cover_letter(profile, selected_job)
        return render_template('cover_letter.html', cover=cover, jobs=jobs)

    return render_template('cover_letter.html', jobs=session.get('jobs', []))

@app.route('/agent', methods=['GET', 'POST'])
def agent():
    response = None

    if request.method == 'POST':
        user_prompt = request.form.get('message', '').strip()

        if user_prompt:
            profile = session.get('analysis', {})
            if not profile:
                response = "Please upload your CV first so I can find jobs matching your skills."
            else:
                response = run_agent(user_prompt, profile=profile)
                with engine.begin() as conn:
                    conn.execute(agent_history.insert().values(
                        user_request=user_prompt,
                        agent_response=str(response)
                    ))

    return render_template('agent.html', response=response)

if __name__ == '__main__':
    app.run(debug=True)
