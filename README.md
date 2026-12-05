# JobPilot AI
### AI-Powered Job Assistance Platform

**JobPilot AI** is an AI-powered job assistance platform developed to help students and fresh graduates simplify their job search and career preparation.

The platform combines resume analysis, job searching, skill matching, and AI-generated cover letters to help users identify suitable career opportunities.

## 1. Project Overview

JobPilot AI provides an integrated environment where users can upload their CVs, receive AI-based career recommendations, explore job opportunities, and prepare professional cover letters.

The system also includes an Agentic AI assistant that uses different tools to perform job-related tasks.

## 2. Key Features

- **CV Upload:** Upload resumes in PDF and DOCX formats.
- **Resume Analysis:** Analyze CV content and identify technical skills.
- **Career Recommendations:** Suggest relevant job roles based on resume information.
- **Job Search:** Search job opportunities using location, domain, experience level, and work-type filters.
- **Job Matching:** Compare resume skills with job requirements.
- **Cover Letter Generation:** Generate personalized cover letters for job applications.
- **Saved Jobs:** Save and manage interesting job opportunities.
- **Agentic AI Assistant:** Execute job-related tasks through integrated tools.

## 3. Technologies Used

| Category | Technologies |
|---|---|
| Backend | Python, Flask |
| Frontend | HTML5, CSS3, JavaScript, Bootstrap 5 |
| Database | MySQL |
| ORM | SQLAlchemy |
| AI Integration | Groq API |
| Resume Processing | PyPDF2, python-docx |
| Web Server | Gunicorn, Nginx |
| Cloud Platform | AWS EC2 |
| Operating System | Ubuntu Linux |

## 4. Installation and Setup

Follow these steps to run JobPilot AI locally.

### Step 1: Clone the Repository

```bash
git clone https://github.com/Syeda-Arman019/JobPilot-AI.git
cd JobPilot-AI
```

### Step 2: Create a Virtual Environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**Linux / Ubuntu:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create a `.env` file in the project's root directory and configure the following variables:

```env
GROQ_API_KEY=your_groq_api_key
FLASK_SECRET_KEY=your_secret_key
DATABASE_URL=mysql+pymysql://username:password@localhost/jobpilot_db
```

Replace the sample values with your own configuration. Do not share or upload actual API keys, passwords, or secret credentials.

### Step 5: Configure MySQL Database

1. Install and start MySQL.
2. Create the project database:

```sql
CREATE DATABASE jobpilot_db;
```

3. Configure the MySQL connection using the `DATABASE_URL` environment variable.
4. Ensure the application's database tables are initialized before running the application.

### Step 6: Run the Application

```bash
python app.py
```

Once the Flask application starts successfully, open the local application in your web browser.

## 5. Main Application Modules

- Dashboard
- Resume Upload and Analysis
- Job Search
- Matched Jobs
- Saved Jobs
- Cover Letter Generator
- Agentic AI Assistant

## 6. Live Deployment

The application is deployed on an AWS EC2 Ubuntu server.

**Live Application:**  
https://jobpilotai2026.duckdns.org

## 7. Source Code Repository

**GitHub Repository:**  
https://github.com/Syeda-Arman019/JobPilot-AI

## 8. Developer Information

**Developed by:** Syeda Arman Shah  
**Project:** JobPilot AI  
**Year:** 2026
