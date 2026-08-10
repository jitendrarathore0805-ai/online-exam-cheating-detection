from flask import Flask, render_template, request, redirect, session, url_for, flash
import csv
import os
import smtplib
from email.message import EmailMessage
from datetime import datetime
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(__name__)
app.secret_key = "supersecretkey123"

@app.after_request
def add_header(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

QUESTION_FILE = "questions.csv"
RESULT_FILE = "results.csv"
ATTEMPT_FILE = "attempted.txt"
PASSWORD_FILE = "exam_password.txt"
PHOTO_FOLDER = "student_photos"


# =========================================================
# EMAIL CONFIGURATION
# =========================================================

# Set these as environment variables.
#
# Windows CMD example:
# set SMTP_EMAIL=your_email@gmail.com
# set SMTP_PASSWORD=your_16_digit_app_password
# set TEACHER_EMAIL=teacher_email@example.com

SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
TEACHER_EMAIL = os.getenv("TEACHER_EMAIL")

def send_warning_email(student_name, student_email, user_id, warning_number):

    if not SMTP_EMAIL or not SMTP_PASSWORD or not TEACHER_EMAIL:
        print("WARNING: Email configuration is missing.")
        print("Please set SMTP_EMAIL, SMTP_PASSWORD and TEACHER_EMAIL.")
        return False

    try:

        current_time = datetime.now().strftime("%d-%m-%Y %I:%M:%S %p")

        message = EmailMessage()

        message["Subject"] = (
            f"Online Exam Alert - Warning {warning_number} - "
            f"{student_name}"
        )

        message["From"] = SMTP_EMAIL
        message["To"] = TEACHER_EMAIL

        email_body = f"""
Online Examination Monitoring Alert

A possible exam rule violation has been detected.

----------------------------------------
Student Information
----------------------------------------

Student Name       : {student_name}
Enrollment/User ID : {user_id}
MITS Email         : {student_email}

----------------------------------------
Incident Information
----------------------------------------

Event              : Tab Switching
Warning Number     : {warning_number}
Detected At        : {current_time}

----------------------------------------

The student switched away from the examination page.

The student's registered photo is attached
if it is available in the system.

Please review this incident.

MITS Online Examination System
"""

        message.set_content(email_body)

        # ==========================================
        # FIND STUDENT PHOTO
        # ==========================================

        photo_path = os.path.join(
            PHOTO_FOLDER,
            user_id + ".jpg"
        )

        # ==========================================
        # ATTACH STUDENT PHOTO
        # ==========================================

        if os.path.exists(photo_path):

            with open(photo_path, "rb") as photo:

                photo_data = photo.read()

            message.add_attachment(
                photo_data,
                maintype="image",
                subtype="jpeg",
                filename=f"{user_id}.jpg"
            )

            print("Student photo attached:", photo_path)

        else:

            print("Student photo not found:", photo_path)

        # ==========================================
        # SEND EMAIL
        # ==========================================

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:

            smtp.login(
                SMTP_EMAIL,
                SMTP_PASSWORD
            )

            smtp.send_message(message)

        print(
            f"Warning email sent successfully for {student_email}"
        )

        return True

    except Exception as e:

        print("Email sending failed:", e)

        return False
    
@app.route("/")
def home():
    return render_template("home.html")

@app.route("/student", methods=["GET", "POST"])
def student_login():

    if "user" in session and not session.get("submitted"):
        return redirect(url_for("exam"))

    if request.method == "POST":

        session.clear()

        email = request.form.get("email", "").strip()
        user = request.form.get("username", "").strip()
        Name = request.form.get("Name", "").strip()
        entered_password = request.form.get("password", "")


        if not email.endswith("@mitsgwl.ac.in"):
            flash("Only MITS email allowed")
            return redirect(url_for("student_login"))

        if not os.path.exists(PASSWORD_FILE):
            return "Exam password not set by teacher!"

        with open(PASSWORD_FILE, "r") as f:
            correct_password = f.read().strip()

        if entered_password != correct_password:
            flash("Please enter correct password")
            return redirect(url_for("student_login"))

        if os.path.exists(ATTEMPT_FILE):

            with open(ATTEMPT_FILE, "r") as f:

                if user in f.read().splitlines():

                    flash("You have already submitted the exam")
                    return redirect(url_for("student_login"))

        session["user"] = user
        session["email"] = email
        session["Name"] = Name

        session["submitted"] = False
        session["warnings"] = 0
        session["time_taken"] = 0

        return redirect(url_for("exam"))

    return render_template("login.html")

@app.route("/warning", methods=["POST"])
def warning():

    if "user" not in session:
        return "unauthorized", 401

    if session.get("submitted"):
        return "submitted"

   
    if "warnings" not in session:
        session["warnings"] = 0
    session["warnings"] += 1

    warning_number = session["warnings"]

    student_name = session.get("Name", "Unknown Student")
    student_email = session.get("email", "Unknown Email")
    user_id = session.get("user", "Unknown User")

    send_warning_email(
        student_name=student_name,
        student_email=student_email,
        user_id=user_id,
        warning_number=warning_number
    )

    if warning_number >= 3:

        session["submitted"] = True

        return "submit"

    return "ok"

@app.route("/exam", methods=["GET", "POST"])
def exam():

    if "user" not in session:
        return redirect("/student")

    if session.get("submitted") is True:

        return redirect(url_for("result"))

    if os.path.exists(ATTEMPT_FILE):

        with open(ATTEMPT_FILE, "r") as f:

            if session["user"] in f.read().splitlines():

                return redirect(url_for("result_locked"))

    if request.method == "POST":

        score = 0

        with open(QUESTION_FILE, "r") as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if request.form.get(f"q{i}") == row["answer"]:
                    score += 1
    
        time_taken = request.form.get("time_taken")
        if time_taken:
            try:
                session["time_taken"] = int(time_taken)
            except ValueError:
                session["time_taken"] = 0
        else:
            session["time_taken"] = 0
        with open(RESULT_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                session["user"],
                score
            ])
        with open(ATTEMPT_FILE, "a") as f:
            f.write(session["user"] + "\n")
        session["submitted"] = True
        return redirect(url_for("result"))
    with open(QUESTION_FILE, "r") as f:
        questions = list(csv.DictReader(f))
    return render_template(
        "exam.html",
        questions=questions
    )
@app.route("/teacher", methods=["GET", "POST"])
def teacher_login():

    if request.method == "POST":
        if (
            request.form.get("username") == "admin"
            and
            request.form.get("password") == "AIML"
        ):
            session["teacher"] = True
            return redirect(url_for("teacher_dashboard"))
        else:
            flash("Invalid Login")
            return redirect(url_for("teacher_login"))
        
    return render_template("teacher_login.html")
@app.route("/teacher/dashboard")
def teacher_dashboard():

    if "teacher" not in session:

        return redirect(url_for("teacher_login"))

    return render_template("teacher_dashboard.html")

@app.route("/teacher/set_password", methods=["POST"])
def set_password():

    if "teacher" not in session:

        return redirect(url_for("teacher_login"))

    password = request.form.get("password")

    with open(PASSWORD_FILE, "w") as f:

        f.write(password)

    flash("Password set successfully")

    return redirect(url_for("teacher_dashboard"))

@app.route("/teacher/results")
def teacher_results():

    if "teacher" not in session:

        return redirect(url_for("teacher_login"))

    results = []

    if os.path.exists(RESULT_FILE):

        with open(RESULT_FILE, "r") as f:

            reader = csv.reader(f)

            for row in reader:

                if len(row) >= 2:

                    results.append({
                        "name": row[0],
                        "score": row[1]
                    })

    return render_template(
        "teacher_results.html",
        results=results
    )
@app.route("/upload", methods=["POST"])
def upload():

    if "teacher" not in session:

        return redirect(url_for("teacher_login"))

    file = request.files.get("file")

    if file:

        file.save(QUESTION_FILE)

        flash("Questions file uploaded successfully")

    return redirect(url_for("teacher_dashboard"))

@app.route("/result")
def result():

    if (
        "user" not in session
        or
        "submitted" not in session
    ):

        return redirect(url_for("student_login"))

    score = 0

    if os.path.exists(RESULT_FILE):

        with open(RESULT_FILE, "r") as f:

            data = list(csv.reader(f))

            for row in data:

                if len(row) >= 2:

                    if row[0] == session["user"]:

                        score = int(row[1])

    return render_template(
        "result.html",
        score=score,
        user=session["user"],
        Name=session["Name"],
        time_taken=session.get("time_taken")
    )

@app.route("/result_locked")
def result_locked():

    flash("You have already submitted the exam")

    return redirect(url_for("student_login"))

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("home"))

if __name__ == "__main__":

    app.run(debug=True)