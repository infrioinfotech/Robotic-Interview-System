from flask import Flask, render_template, request, redirect, url_for, flash, session, make_response
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from sentence_transformers import SentenceTransformer
from rapidfuzz import fuzz
import os
import smtplib
import pandas as pd
import json
import wikipedia

# =================== Configuration ===================

app = Flask(__name__)
app.secret_key = 'us@2003'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'doc', 'docx'}

model = SentenceTransformer('all-MiniLM-L6-v2')

# Email Configuration
HR_EMAIL = "manwanisp21@gmail.com"
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USERNAME = "udayp1298@gmail.com"
SMTP_PASSWORD = "hvdn kita vagg rlkz"

# =================== Load Questions ===================

with open('questions.json', 'r') as f:
    questions_data = json.load(f)

# =================== Utility Functions ===================

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def send_email_with_resume(to_email, subject, body, resume_path):
    msg = MIMEMultipart()
    msg['From'] = SMTP_USERNAME
    msg['To'] = to_email
    msg['Subject'] = subject

    msg.attach(MIMEText(body, 'plain'))

    with open(resume_path, 'rb') as f:
        attach = MIMEApplication(f.read(), _subtype="pdf")
        attach.add_header('Content-Disposition', 'attachment', filename=os.path.basename(resume_path))
        msg.attach(attach)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(msg)

def save_to_excel(data):
    try:
        df = pd.read_excel('candidates.xlsx')
    except FileNotFoundError:
        df = pd.DataFrame(columns=[
            'Name', 'Email', 'Phone', 'Field', 'Subfield', 'Skill',
            'Resume', 'MockInterview', 'Score', 'Date', 'Status'
        ])

    new_row = {
        'Name': data['name'],
        'Email': data['email'],
        'Phone': data['phone'],
        'Field': data['field'],
        'Subfield': data.get('subfield', ''),
        'Skill': data.get('skill', ''),
        'Resume': data['resume'],
        'MockInterview': data.get('mock_interview', ''),
        'Score': data.get('score', 0),
        'Date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'Status': 'Pending' if data.get('score', 0) <= 5 else 'Sent to HR'
    }

    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    df.to_excel('candidates.xlsx', index=False)

def external_validate(term, user_answer):
    try:
        summary = wikipedia.summary(term, sentences=1).lower()
        return any(word in summary for word in user_answer.split())
    except:
        return False

def validate_answer(user_answer, correct_answer, keywords=None):
    user_answer = user_answer.strip().lower()
    correct_answer = correct_answer.strip().lower()

    if keywords:
        matched = sum(1 for k in keywords if k in user_answer)
        if matched >= 4:
            return 1.5

    similarity = fuzz.partial_ratio(user_answer, correct_answer)
    if similarity >= 80:
        return 2
    elif similarity >= 60:
        return 1

    if keywords and external_validate(keywords[0], user_answer):
        return 2

    return 0

def send_resume_to_hr(session_data, field, score):
    resume_path = os.path.join(app.config['UPLOAD_FOLDER'], session_data.get('resume'))
    subject = f"New Qualified Candidate: {session_data.get('name')} ({field}) - Score: {score}/10"
    body = f"""
Candidate Details:
Name: {session_data.get('name')}
Email: {session_data.get('email')}
Phone: {session_data.get('phone')}
Field: {field}
Major Skill: {session_data.get('skill')}
Score: {score}/10

The candidate's resume is attached.
"""
    try:
        send_email_with_resume(HR_EMAIL, subject, body, resume_path)
        flash('Your resume has been successfully sent to HR!', 'success')
    except Exception as e:
        print(f"Failed to send email: {e}")
        flash('Could not send your resume to HR. Please contact support.', 'error')

# =================== Routes ===================

@app.route('/', methods=['GET', 'POST'])
def stage1():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        phone = request.form.get('phone')
        field = request.form.get('field')
        subfield = request.form.get('subfield')
        skill = request.form.get('skill')

        if 'resume' not in request.files:
            flash('No resume file uploaded')
            return redirect(request.url)

        file = request.files['resume']
        if file.filename == '':
            flash('No selected file')
            return redirect(request.url)

        if file and allowed_file(file.filename):
            filename = f"{name.replace(' ', '_')}_{file.filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            session_data = {
                'name': name, 'email': email, 'phone': phone,
                'field': field, 'subfield': subfield,
                'skill': skill, 'resume': filename
            }

            for key, value in session_data.items():
                session[key] = value

            response = make_response(redirect(url_for('stage2')))
            response.set_cookie("clearTimer", "1", max_age=10)
            return response

        flash('Invalid file type. Allowed types are pdf, doc, docx')
        return redirect(request.url)

    return render_template('stage1.html')

@app.route('/stage2', methods=['GET', 'POST'])
def stage2():
    if 'name' not in session:
        return redirect(url_for('stage1'))

    field = session.get('field', 'general')
    mock_questions = questions_data.get(field, {}).get('mock', [])
    mock_questions = questions_data.get(field, {}).get('mock', [])


    if request.method == 'POST':
        answers = {f"q{i}": request.form.get(f"q{i}", "") for i in range(1, len(mock_questions) + 1)}
        session['mock_interview'] = answers
        return redirect(url_for('stage3'))

    return render_template('stage2.html', questions=mock_questions, field=field)


@app.route('/stage3', methods=['GET', 'POST'])
def stage3():
    if 'name' not in session:
        return redirect(url_for('stage1'))

    field = session.get('field')
    subfield = session.get('subfield')
    skill = session.get('skill')
    final_questions = questions_data.get(field, {}).get(subfield, {}).get(skill, {}).get('final', [])

    answers = {}
    correct_answers = {}
    score = 0

    if request.method == 'POST':
        final_answers = json.loads(request.form.get('finalAnswers', '{}'))

        for i, q in enumerate(final_questions, start=1):
            key = f"q{i}"
            user_answer = final_answers.get(key, "").strip()
            correct_answer = q['answer'].strip()
            keywords = q.get('keywords', [])

            if not user_answer:
                continue

            marks = validate_answer(user_answer, correct_answer, keywords)
            score += marks

            answers[key] = user_answer
            correct_answers[key] = correct_answer

        session['final_answers'] = answers
        session['correct_answers'] = correct_answers
        session['score'] = score

        candidate_data = {
            'name': session.get('name'),
            'email': session.get('email'),
            'phone': session.get('phone'),
            'field': field,
            'subfield': subfield,
            'skill': skill,
            'resume': session.get('resume'),
            'mock_interview': str(session.get('mock_interview', {})),
            'score': score,
            'date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'status': 'Sent to HR' if score >= 5 else 'Pending'
        }
        save_to_excel(candidate_data)

        if score >= 5:
            send_resume_to_hr(session, field, score)

        response = make_response(redirect(url_for('results')))
        response.set_cookie("clearTimer", "1", max_age=10)
        return response

    return render_template('stage3.html', questions=list(enumerate(final_questions, start=1)), field=field)

@app.route('/results')
def results():
    if 'name' not in session:
        return redirect(url_for('stage1'))

    return render_template(
        'results.html',
        name=session.get('name'),
        score=session.get('score'),
        total=10,
        field=session.get('field'),
        answers=session.get('final_answers', {}),
        correct_answers=session.get('correct_answers', {})
    )

@app.route('/disqualified')
def disqualified():
    return render_template('disqualified.html')

# =================== Run Server ===================

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.run(debug=True)
