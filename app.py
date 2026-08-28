import os
import sys
from functools import wraps
from flask import Flask, jsonify, render_template, request, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
import psycopg2
from psycopg2 import errors

# Load .env variables manually to avoid extra dependencies
def load_env():
    env_paths = [
        os.path.join(os.path.dirname(__file__), ".env"),
        os.path.join(os.path.dirname(__file__), "..", ".env"),
        os.path.abspath(".env")
    ]
    for env_path in env_paths:
        if os.path.exists(env_path):
            try:
                with open(env_path, "r") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, val = line.split("=", 1)
                            key = key.strip()
                            val = val.strip().strip("'\"")
                            if key not in os.environ:
                                os.environ[key] = val
                break
            except Exception as e:
                print(f"Warning: Could not read {env_path}: {e}")

load_env()

# Configure template directory dynamically
current_dir = os.path.dirname(os.path.abspath(__file__))
template_dir = os.path.join(current_dir, "templates")
if not os.path.exists(template_dir):
    template_dir = os.path.join(current_dir, "..", "templates")
template_dir = os.path.abspath(template_dir)

app = Flask(__name__, template_folder=template_dir)
app.secret_key = os.getenv("SECRET_KEY", "teacher_live_attendance_private_key_2026")


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        database=os.getenv("DB_NAME", "attendance_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "Jpr@2005")
    )


def init_db():
    """Ensure all required tables and sample seed data exist."""
    try:
        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()

        # 1. Teachers table (Private Credentials)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS teachers (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                full_name VARCHAR(100) NOT NULL,
                email VARCHAR(100),
                department VARCHAR(100),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Default teacher credentials if not present
        cursor.execute("SELECT COUNT(*) FROM teachers;")
        if cursor.fetchone()[0] == 0:
            cursor.execute("""
                INSERT INTO teachers (username, password_hash, full_name, email, department)
                VALUES 
                (%s, %s, %s, %s, %s),
                (%s, %s, %s, %s, %s);
            """, (
                'teacher', generate_password_hash('teacher@123'), 'Faculty Teacher', 'teacher@college.edu', 'ECE',
                'admin', generate_password_hash('admin@123'), 'Department Admin', 'admin@college.edu', 'ECE'
            ))

        # 2. Students table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id SERIAL PRIMARY KEY,
                roll_no VARCHAR(20) UNIQUE NOT NULL,
                student_name VARCHAR(100) NOT NULL,
                parent_phone VARCHAR(20),
                parent_name VARCHAR(100),
                department VARCHAR(100),
                semester VARCHAR(20)
            );
        """)

        # 3. Subjects table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS subjects (
                id SERIAL PRIMARY KEY,
                subject_name VARCHAR(100) UNIQUE NOT NULL
            );
        """)

        # 4. Lectures table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS lectures (
                id SERIAL PRIMARY KEY,
                subject_id INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
                lecture_name VARCHAR(100) NOT NULL
            );
        """)

        # 5. Attendance table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id SERIAL PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
                status VARCHAR(20) NOT NULL,
                attendance_date DATE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT unique_student_lecture_date UNIQUE (student_id, subject_id, lecture_id, attendance_date)
            );
        """)

        # 6. Practicals table (for Practical sessions)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS practicals (
                id SERIAL PRIMARY KEY,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                practical_name VARCHAR(150) NOT NULL,
                teacher_name VARCHAR(100),
                batch_name VARCHAR(50) DEFAULT 'A1',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Ensure practicals data is populated
        cursor.execute("SELECT COUNT(*) FROM practicals;")
        if cursor.fetchone()[0] == 0:
            practicals_data = [
                (1, 'BEV - Practical', 'Prof. Godase', 'A1'),
                (1, 'BEV - Practical', 'Prof. Godase', 'A2'),
                (1, 'BEV - Practical', 'Prof. Godase', 'A3'),

                (2, 'IDT - Practical', 'Prof. Kadam', 'A1'),
                (2, 'IDT - Practical', 'Prof. Kadam', 'A2'),
                (2, 'IDT - Practical', 'Prof. Kadam', 'A3'),

                (3, 'NT - Practical', 'Prof. Rajkumari', 'A1'),
                (3, 'NT - Practical', 'Prof. Rajkumari', 'A2'),
                (3, 'NT - Practical', 'Prof. Rajkumari', 'A3'),

                (4, 'CPP - Practical', 'Prof. Pawar', 'A1'),
                (4, 'CPP - Practical', 'Prof. Pawar', 'A2'),
                (4, 'CPP - Practical', 'Prof. Pawar', 'A3'),

                (5, 'FPP - Practical', 'Prof. Shivbhakti', 'A1'),
                (5, 'FPP - Practical', 'Prof. Shivbhakti', 'A2'),
                (5, 'FPP - Practical', 'Prof. Shivbhakti', 'A3'),

                (6, 'DS - Practical', 'Prof. Salger', 'A1'),
                (6, 'DS - Practical', 'Prof. Salger', 'A2'),
                (6, 'DS - Practical', 'Prof. Salger', 'A3')
            ]
            for p in practicals_data:
                cursor.execute("""
                    INSERT INTO practicals (subject_id, practical_name, teacher_name, batch_name)
                    VALUES (%s, %s, %s, %s);
                """, p)

        # 7. Practical Exercises / Code repository table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS practical_sessions (
                id SERIAL PRIMARY KEY,
                lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
                title VARCHAR(200) NOT NULL,
                description TEXT,
                code_snippet TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        cursor.close()
        conn.close()
        print("Database schema initialized and verified.")
    except Exception as e:
        print(f"Database initialization note: {e}")


# Initialize database on module load
init_db()


def teacher_required(f):
    """Decorator to protect teacher routes from unauthorized/student access."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "teacher_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "message": "Teacher authentication required.", "redirect": "/login"}), 401
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated_function


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if "teacher_id" in session:
            return redirect("/attendance")
        return render_template("login.html")

    data = request.get_json(silent=True) or request.form
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        return jsonify({"success": False, "message": "Username and password are required."}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, username, password_hash, full_name, department
            FROM teachers
            WHERE LOWER(username) = LOWER(%s);
        """, (username,))
        teacher = cursor.fetchone()
        cursor.close()
        conn.close()

        if teacher and check_password_hash(teacher[2], password):
            session["teacher_id"] = teacher[0]
            session["teacher_username"] = teacher[1]
            session["teacher_name"] = teacher[3]
            session["teacher_dept"] = teacher[4]
            return jsonify({
                "success": True,
                "message": f"Welcome, {teacher[3]}!",
                "redirect": "/attendance"
            }), 200
        else:
            return jsonify({
                "success": False,
                "message": "Invalid User ID or Password. Access denied."
            }), 401

    except Exception as e:
        print(f"Login error: {e}")
        return jsonify({"success": False, "message": "Server error during login."}), 500


@app.route("/logout", methods=["GET"])
def logout():
    session.clear()
    return redirect("/login")


@app.route("/api/teacher-profile", methods=["GET"])
@teacher_required
def get_teacher_profile():
    return jsonify({
        "logged_in": True,
        "teacher_id": session.get("teacher_id"),
        "username": session.get("teacher_username"),
        "full_name": session.get("teacher_name"),
        "department": session.get("teacher_dept")
    }), 200


@app.route("/api/change-password", methods=["POST"])
@teacher_required
def change_password():
    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    if not old_password or not new_password:
        return jsonify({"success": False, "message": "Current and new passwords are required."}), 400

    if len(new_password) < 6:
        return jsonify({"success": False, "message": "New password must be at least 6 characters."}), 400

    try:
        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()
        cursor.execute("SELECT password_hash FROM teachers WHERE id = %s;", (session["teacher_id"],))
        row = cursor.fetchone()

        if not row or not check_password_hash(row[0], old_password):
            cursor.close()
            conn.close()
            return jsonify({"success": False, "message": "Incorrect current password."}), 400

        new_hash = generate_password_hash(new_password)
        cursor.execute("UPDATE teachers SET password_hash = %s WHERE id = %s;", (new_hash, session["teacher_id"]))
        cursor.close()
        conn.close()

        return jsonify({"success": True, "message": "Password updated successfully!"}), 200
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/lectures/<int:lecture_id>/practicals", methods=["GET"])
def get_lecture_practicals(lecture_id):
    """Fetch all practical exercises linked to a specific lecture."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, lecture_id, title, description, code_snippet, created_at
            FROM practical_sessions
            WHERE lecture_id = %s
            ORDER BY id ASC;
        """, (lecture_id,))
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        practicals = []
        for r in rows:
            practicals.append({
                "id": r[0],
                "lecture_id": r[1],
                "title": r[2],
                "description": r[3] or "",
                "code_snippet": r[4] or "",
                "created_at": r[5].strftime("%Y-%m-%d %H:%M:%S") if r[5] else ""
            })

        return jsonify({"success": True, "practicals": practicals, "count": len(practicals)}), 200
    except Exception as e:
        print(f"Error fetching practicals for lecture {lecture_id}: {e}")
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/practicals", methods=["POST"])
@teacher_required
def create_practical():
    """Create and save a new practical exercise linked to a lecture."""
    try:
        data = request.get_json(silent=True) or {}
        lecture_id = data.get("lecture_id")
        title = (data.get("title") or "").strip()
        description = (data.get("description") or "").strip()
        code_snippet = (data.get("code_snippet") or "").strip()

        if not lecture_id or not title:
            return jsonify({"success": False, "message": "Lecture ID and Title are required."}), 400

        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO practical_sessions (lecture_id, title, description, code_snippet)
            VALUES (%s, %s, %s, %s)
            RETURNING id, lecture_id, title, description, code_snippet, created_at;
        """, (lecture_id, title, description, code_snippet))

        new_row = cursor.fetchone()
        cursor.close()
        conn.close()

        created_practical = {
            "id": new_row[0],
            "lecture_id": new_row[1],
            "title": new_row[2],
            "description": new_row[3] or "",
            "code_snippet": new_row[4] or "",
            "created_at": new_row[5].strftime("%Y-%m-%d %H:%M:%S") if new_row[5] else ""
        }

        return jsonify({
            "success": True,
            "message": "Practical exercise created successfully!",
            "practical": created_practical
        }), 201

    except Exception as e:
        print(f"Error creating practical: {e}")
        return jsonify({"success": False, "message": str(e)}), 500



@app.route("/")
def home():
    if "teacher_id" in session:
        return redirect("/attendance")
    return redirect("/login")


@app.route("/attendance")
@teacher_required
def attendance():
    return render_template("attendance.html")



@app.route("/students", methods=["GET"])
def get_students():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, roll_no, student_name, department, semester
            FROM students
            ORDER BY 
                CASE WHEN roll_no ~ '^[0-9]+$' THEN CAST(roll_no AS INTEGER) ELSE 999999 END,
                roll_no;
        """)

        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        students_data = []
        for row in rows:
            students_data.append({
                "id": row[0],
                "student_id": row[0],
                "roll_no": row[1],
                "student_name": row[2],
                "name": row[2],
                "department": row[3],
                "semester": row[4]
            })

        return jsonify(students_data), 200
    except Exception as e:
        print(f"Error fetching students: {e}")
        return jsonify({"error": "Unable to fetch students"}), 500


@app.route("/subjects", methods=["GET"])
def get_subjects():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, subject_name
            FROM subjects
            ORDER BY id;
        """)

        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        subjects_data = []
        for row in rows:
            subjects_data.append({
                "id": row[0],
                "subject_name": row[1]
            })

        return jsonify(subjects_data), 200
    except Exception as e:
        print(f"Error fetching subjects: {e}")
        return jsonify({"error": "Unable to fetch subjects"}), 500


@app.route("/lectures/<int:subject_id>", methods=["GET"])
def get_lectures(subject_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, lecture_name
            FROM lectures
            WHERE subject_id = %s
            ORDER BY id;
        """, (subject_id,))

        rows = cursor.fetchall()

        # Check which lectures have attendance submitted
        cursor.execute("""
            SELECT DISTINCT lecture_id
            FROM attendance
            WHERE subject_id = %s;
        """, (subject_id,))
        conducted_lec_ids = {r[0] for r in cursor.fetchall()}

        cursor.close()
        conn.close()

        lectures_data = []
        next_lecture_id = None

        for row in rows:
            is_conducted = row[0] in conducted_lec_ids
            if not is_conducted and next_lecture_id is None:
                next_lecture_id = row[0]
            lectures_data.append({
                "id": row[0],
                "lecture_name": row[1],
                "conducted": is_conducted
            })

        if next_lecture_id is None and len(rows) > 0:
            next_lecture_id = rows[0][0]

        return jsonify({
            "lectures": lectures_data,
            "conducted_count": len(conducted_lec_ids),
            "total_lectures": len(rows),
            "recommended_lecture_id": next_lecture_id
        }), 200
    except Exception as e:
        print(f"Error fetching lectures: {e}")
        return jsonify({"error": "Unable to fetch lectures"}), 500


@app.route("/practicals/<int:subject_id>", methods=["GET"])
@app.route("/api/practicals/<int:subject_id>", methods=["GET"])
def get_subject_practicals(subject_id):
    """Fetch practical sessions for a subject with auto-recommendation, teacher name, and batch."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, practical_name, teacher_name, batch_name
            FROM practicals
            WHERE subject_id = %s
            ORDER BY id;
        """, (subject_id,))

        rows = cursor.fetchall()

        # Check which practicals have attendance submitted
        cursor.execute("""
            SELECT DISTINCT practical_id
            FROM attendance
            WHERE subject_id = %s AND session_type = 'Practical';
        """, (subject_id,))
        conducted_prac_ids = {r[0] for r in cursor.fetchall() if r[0] is not None}

        cursor.close()
        conn.close()

        practicals_data = []
        next_prac_id = None

        for row in rows:
            is_conducted = row[0] in conducted_prac_ids
            if not is_conducted and next_prac_id is None:
                next_prac_id = row[0]
            practicals_data.append({
                "id": row[0],
                "practical_name": row[1],
                "teacher_name": row[2] or "Prof. Faculty",
                "batch_name": row[3] or "A1",
                "conducted": is_conducted
            })

        if next_prac_id is None and len(rows) > 0:
            next_prac_id = rows[0][0]

        return jsonify({
            "practicals": practicals_data,
            "conducted_count": len(conducted_prac_ids),
            "total_practicals": len(rows),
            "recommended_practical_id": next_prac_id
        }), 200
    except Exception as e:
        print(f"Error fetching practicals: {e}")
        return jsonify({"error": "Unable to fetch practicals"}), 500


@app.route("/api/mark-roll", methods=["POST"])
def mark_by_roll():
    try:
        data = request.get_json(silent=True) or {}
        roll_no = str(data.get("roll_no", "")).strip()
        subject_id = data.get("subject_id")
        lecture_id = data.get("lecture_id")
        attendance_date = data.get("attendance_date")

        if not roll_no or not subject_id or not lecture_id or not attendance_date:
            return jsonify({
                "success": False,
                "message": "Roll No, Subject, Lecture, and Date are required."
            }), 400

        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()

        # 1. Lookup student by roll_no
        cursor.execute("""
            SELECT id, roll_no, student_name, department, semester
            FROM students
            WHERE LOWER(TRIM(roll_no)) = LOWER(%s);
        """, (roll_no,))
        student = cursor.fetchone()

        if not student:
            cursor.close()
            conn.close()
            return jsonify({
                "success": False,
                "message": f"Student with Roll No '{roll_no}' not found in database."
            }), 404

        student_id = student[0]
        student_roll = student[1]
        student_name = student[2]
        dept = student[3] or ""
        sem = student[4] or ""

        # 2. Check if already marked for this session
        cursor.execute("""
            SELECT id, status, TO_CHAR(created_at, 'HH12:MI:SS AM') as marked_time
            FROM attendance
            WHERE student_id = %s AND subject_id = %s AND lecture_id = %s AND attendance_date = %s;
        """, (student_id, subject_id, lecture_id, attendance_date))
        existing = cursor.fetchone()

        if existing:
            cursor.close()
            conn.close()
            return jsonify({
                "success": False,
                "already_marked": True,
                "message": f"Roll No {student_roll} ({student_name}) is already marked Present at {existing[2]}!",
                "student": {
                    "id": student_id,
                    "roll_no": student_roll,
                    "student_name": student_name,
                    "department": dept,
                    "semester": sem,
                    "attendance_id": existing[0],
                    "marked_time": existing[2]
                }
            }), 200

        # 3. Insert Attendance Record
        cursor.execute("""
            INSERT INTO attendance (student_id, subject_id, lecture_id, status, attendance_date)
            VALUES (%s, %s, %s, 'Present', %s)
            RETURNING id, TO_CHAR(created_at, 'HH12:MI:SS AM');
        """, (student_id, subject_id, lecture_id, attendance_date))

        new_record = cursor.fetchone()
        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": f"✅ Marked Present: Roll No {student_roll} - {student_name}",
            "student": {
                "id": student_id,
                "roll_no": student_roll,
                "student_name": student_name,
                "department": dept,
                "semester": sem,
                "attendance_id": new_record[0],
                "marked_time": new_record[1]
            }
        }), 200

    except Exception as e:
        print(f"Error marking attendance: {e}")
        return jsonify({
            "success": False,
            "message": "Error marking attendance in database."
        }), 500


@app.route("/api/session-attendance", methods=["GET"])
def get_session_attendance():
    try:
        subject_id = request.args.get("subject_id")
        lecture_id = request.args.get("lecture_id")
        practical_id = request.args.get("practical_id")
        session_type = request.args.get("session_type") or "Lecture"
        attendance_date = request.args.get("attendance_date")

        if not subject_id or not attendance_date:
            return jsonify([]), 200

        if session_type == "Practical" and (not practical_id or str(practical_id).strip() == ""):
            return jsonify([]), 200

        if session_type == "Lecture" and (not lecture_id or str(lecture_id).strip() == ""):
            return jsonify([]), 200

        conn = get_db_connection()
        cursor = conn.cursor()

        if session_type == "Practical":
            cursor.execute("""
                SELECT 
                    a.id as attendance_id,
                    s.id as student_id,
                    s.roll_no,
                    s.student_name,
                    s.department,
                    s.semester,
                    a.status,
                    TO_CHAR(a.created_at, 'HH12:MI:SS AM') as marked_time,
                    a.teacher_name
                FROM attendance a
                JOIN students s ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.practical_id = %s AND a.attendance_date = %s AND a.session_type = 'Practical'
                ORDER BY a.created_at DESC;
            """, (int(subject_id), int(practical_id), attendance_date))
        else:
            cursor.execute("""
                SELECT 
                    a.id as attendance_id,
                    s.id as student_id,
                    s.roll_no,
                    s.student_name,
                    s.department,
                    s.semester,
                    a.status,
                    TO_CHAR(a.created_at, 'HH12:MI:SS AM') as marked_time,
                    a.teacher_name
                FROM attendance a
                JOIN students s ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.lecture_id = %s AND a.attendance_date = %s AND (a.session_type = 'Lecture' OR a.session_type IS NULL)
                ORDER BY a.created_at DESC;
            """, (subject_id, lecture_id, attendance_date))

        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        results = []
        for r in rows:
            results.append({
                "attendance_id": r[0],
                "student_id": r[1],
                "roll_no": r[2],
                "student_name": r[3],
                "department": r[4],
                "semester": r[5],
                "status": r[6],
                "marked_time": r[7],
                "teacher_name": r[8] or "Prof. Faculty"
            })

        return jsonify(results), 200
    except Exception as e:
        print(f"Error getting session attendance: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/unmark-roll", methods=["POST"])
def unmark_by_roll():
    try:
        data = request.get_json(silent=True) or {}
        attendance_id = data.get("attendance_id")

        if not attendance_id:
            return jsonify({"success": False, "message": "Attendance ID required"}), 400

        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()

        cursor.execute("DELETE FROM attendance WHERE id = %s RETURNING id;", (attendance_id,))
        deleted = cursor.fetchone()

        cursor.close()
        conn.close()

        if deleted:
            return jsonify({"success": True, "message": "Attendance unmarked successfully."}), 200
        else:
            return jsonify({"success": False, "message": "Record not found."}), 404

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/submit-absentees", methods=["POST"])
def submit_absentees():
    try:
        data = request.get_json(silent=True) or {}
        subject_id = data.get("subject_id")
        session_type = data.get("session_type") or "Lecture"
        lecture_id = data.get("lecture_id")
        practical_id = data.get("practical_id")
        teacher_name = data.get("teacher_name") or "Prof. Faculty"
        attendance_date = data.get("attendance_date")
        raw_absent_rolls = data.get("absent_roll_nos", [])

        if not subject_id or not attendance_date:
            return jsonify({
                "success": False,
                "message": "Subject and Date are required."
            }), 400

        if session_type == "Practical" and not practical_id:
            return jsonify({"success": False, "message": "Practical selection required."}), 400
        elif session_type == "Lecture" and not lecture_id:
            return jsonify({"success": False, "message": "Lecture selection required."}), 400

        # Normalize absent roll numbers
        absent_set = set()
        for r in raw_absent_rolls:
            clean = str(r).strip()
            if clean:
                absent_set.add(clean.lower())

        conn = get_db_connection()
        conn.autocommit = False
        cursor = conn.cursor()

        # Fetch all enrolled students
        cursor.execute("""
            SELECT id, roll_no, student_name, department, semester
            FROM students
            ORDER BY 
                CASE WHEN roll_no ~ '^[0-9]+$' THEN CAST(roll_no AS INTEGER) ELSE 999999 END,
                roll_no;
        """)
        all_students = cursor.fetchall()

        if not all_students:
            conn.rollback()
            cursor.close()
            conn.close()
            return jsonify({
                "success": False,
                "message": "No students found in the database."
            }), 400

        # Clear existing attendance for this session to allow clean update
        if session_type == "Practical":
            cursor.execute("""
                DELETE FROM attendance
                WHERE subject_id = %s AND practical_id = %s AND attendance_date = %s AND session_type = 'Practical';
            """, (subject_id, practical_id, attendance_date))
        else:
            cursor.execute("""
                DELETE FROM attendance
                WHERE subject_id = %s AND lecture_id = %s AND attendance_date = %s AND (session_type = 'Lecture' OR session_type IS NULL);
            """, (subject_id, lecture_id, attendance_date))

        present_list = []
        absent_list = []

        for s in all_students:
            s_id = s[0]
            s_roll = str(s[1]).strip()
            s_name = s[2]
            s_dept = s[3] or ""
            s_sem = s[4] or ""

            is_absent = s_roll.lower() in absent_set
            status = "Absent" if is_absent else "Present"

            if session_type == "Practical":
                cursor.execute("""
                    INSERT INTO attendance (student_id, subject_id, lecture_id, practical_id, session_type, teacher_name, status, attendance_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s);
                """, (s_id, subject_id, lecture_id or 1, practical_id, session_type, teacher_name, status, attendance_date))
            else:
                cursor.execute("""
                    INSERT INTO attendance (student_id, subject_id, lecture_id, practical_id, session_type, teacher_name, status, attendance_date)
                    VALUES (%s, %s, %s, NULL, %s, %s, %s, %s);
                """, (s_id, subject_id, lecture_id, session_type, teacher_name, status, attendance_date))

            # Fetch parent phone
            cursor.execute("SELECT parent_phone, parent_name FROM students WHERE id = %s;", (s_id,))
            p_data = cursor.fetchone() or ("", "")
            parent_phone = p_data[0] or ""
            parent_name = p_data[1] or f"Parent of {s_name}"

            info = {
                "student_id": s_id,
                "roll_no": s_roll,
                "student_name": s_name,
                "parent_name": parent_name,
                "parent_phone": parent_phone,
                "department": s_dept,
                "semester": s_sem,
                "status": status,
                "teacher_name": teacher_name,
                "session_type": session_type
            }

            if is_absent:
                absent_list.append(info)
            else:
                present_list.append(info)

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({
            "success": True,
            "message": f"Attendance recorded: {len(present_list)} Present, {len(absent_list)} Absent ({session_type} - {teacher_name}).",
            "total_students": len(all_students),
            "present_count": len(present_list),
            "absent_count": len(absent_list),
            "absent_students": absent_list,
            "present_students": present_list
        }), 200

    except Exception as e:
        print(f"Error submitting absentees: {e}")
        return jsonify({
            "success": False,
            "message": f"Unable to save attendance: {str(e)}"
        }), 500


def send_whatsapp_direct(to_number, message_text):
    """
    Sends WhatsApp message via Twilio or Meta Cloud API if configured.
    Falls back to prepared click-to-chat payload.
    """
    cleaned_number = "".join(c for c in str(to_number) if c.isdigit())
    if len(cleaned_number) == 10:
        cleaned_number = "91" + cleaned_number

    twilio_sid = os.getenv("TWILIO_ACCOUNT_SID")
    twilio_token = os.getenv("TWILIO_AUTH_TOKEN")
    twilio_from = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")

    meta_token = os.getenv("META_WHATSAPP_TOKEN")
    meta_phone_id = os.getenv("META_PHONE_NUMBER_ID")

    if twilio_sid and twilio_token:
        try:
            import urllib.parse
            import urllib.request
            import base64

            url = f"https://api.twilio.com/2010-04-01/Accounts/{twilio_sid}/Messages.json"
            data = urllib.parse.urlencode({
                "From": twilio_from,
                "To": f"whatsapp:+{cleaned_number}",
                "Body": message_text
            }).encode("utf-8")

            req = urllib.request.Request(url, data=data, method="POST")
            auth_str = base64.b64encode(f"{twilio_sid}:{twilio_token}".encode("utf-8")).decode("utf-8")
            req.add_header("Authorization", f"Basic {auth_str}")

            with urllib.request.urlopen(req) as resp:
                if resp.status in (200, 201):
                    return {"success": True, "provider": "Twilio", "status": "sent"}
        except Exception as e:
            print(f"Twilio WhatsApp dispatch failed: {e}")
            return {"success": False, "provider": "Twilio", "error": str(e)}

    elif meta_token and meta_phone_id:
        try:
            import urllib.request
            import json

            url = f"https://graph.facebook.com/v18.0/{meta_phone_id}/messages"
            payload = json.dumps({
                "messaging_product": "whatsapp",
                "to": cleaned_number,
                "type": "text",
                "text": {"body": message_text}
            }).encode("utf-8")

            req = urllib.request.Request(url, data=payload, method="POST")
            req.add_header("Authorization", f"Bearer {meta_token}")
            req.add_header("Content-Type", "application/json")

            with urllib.request.urlopen(req) as resp:
                if resp.status in (200, 201):
                    return {"success": True, "provider": "Meta Cloud API", "status": "sent"}
        except Exception as e:
            print(f"Meta Cloud WhatsApp dispatch failed: {e}")
            return {"success": False, "provider": "Meta Cloud API", "error": str(e)}

    # Fallback to direct Web/Click-to-chat format
    return {"success": True, "provider": "Direct Link", "status": "ready"}


@app.route("/api/send-whatsapp-alerts", methods=["POST"])
def send_whatsapp_alerts():
    try:
        import urllib.parse
        data = request.get_json(silent=True) or {}
        subject_id = data.get("subject_id")
        session_type = data.get("session_type") or "Lecture"
        lecture_id = data.get("lecture_id")
        practical_id = data.get("practical_id")
        teacher_name = data.get("teacher_name") or "Prof. Faculty"
        attendance_date = data.get("attendance_date")
        lecture_time = data.get("lecture_time") or "Regular Class Hours"

        if not subject_id or not attendance_date:
            return jsonify({"success": False, "message": "Subject and Date are required"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Fetch subject details
        cursor.execute("SELECT subject_name FROM subjects WHERE id = %s;", (subject_id,))
        sub_row = cursor.fetchone()
        subject_name = sub_row[0] if sub_row else "Selected Subject"

        session_label = "Theory Lecture"
        session_item_name = ""

        if session_type == "Practical":
            session_label = "Practical Lab Session"
            cursor.execute("SELECT practical_name, teacher_name FROM practicals WHERE id = %s;", (practical_id,))
            prac_row = cursor.fetchone()
            if prac_row:
                session_item_name = prac_row[0]
                teacher_name = prac_row[1] or teacher_name
            else:
                session_item_name = "Practical Session"

            cursor.execute("""
                SELECT s.id, s.roll_no, s.student_name, s.parent_phone, s.parent_name, s.department
                FROM students s
                JOIN attendance a ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.practical_id = %s AND a.attendance_date = %s AND a.status = 'Absent' AND a.session_type = 'Practical'
                ORDER BY CASE WHEN s.roll_no ~ '^[0-9]+$' THEN CAST(s.roll_no AS INTEGER) ELSE 999999 END;
            """, (subject_id, practical_id, attendance_date))
        else:
            cursor.execute("SELECT lecture_name FROM lectures WHERE id = %s;", (lecture_id,))
            lec_row = cursor.fetchone()
            session_item_name = lec_row[0] if lec_row else "Selected Lecture"

            cursor.execute("""
                SELECT s.id, s.roll_no, s.student_name, s.parent_phone, s.parent_name, s.department
                FROM students s
                JOIN attendance a ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.lecture_id = %s AND a.attendance_date = %s AND a.status = 'Absent' AND (a.session_type = 'Lecture' OR a.session_type IS NULL)
                ORDER BY CASE WHEN s.roll_no ~ '^[0-9]+$' THEN CAST(s.roll_no AS INTEGER) ELSE 999999 END;
            """, (subject_id, lecture_id, attendance_date))

        absent_students = cursor.fetchall()
        cursor.close()
        conn.close()

        if not absent_students:
            return jsonify({
                "success": True,
                "message": f"No absent students for this {session_type.lower()} session.",
                "dispatched_count": 0,
                "alerts": []
            }), 200

        alerts = []
        for s in absent_students:
            s_id, roll_no, student_name, parent_phone, parent_name, dept = s
            parent_phone = parent_phone or "919800000000"

            # Formulate tailored WhatsApp message
            message_text = (
                f"🚨 *ATTENDANCE ALERT - ABSENT NOTIFICATION*\n\n"
                f"Dear Parent,\n"
                f"This is an automated notification from the Attendance Department.\n\n"
                f"👤 *Student:* {student_name}\n"
                f"🔢 *Roll No:* {roll_no}\n"
                f"🏢 *Department:* {dept or 'ECE'}\n"
                f"📚 *Subject:* {subject_name}\n"
                f"🔬 *Session:* {session_label}\n"
                f"📖 *Topic:* {session_item_name}\n"
                f"👨‍🏫 *Faculty / Teacher:* {teacher_name}\n"
                f"📅 *Date:* {attendance_date}\n"
                f"⏰ *Time:* {lecture_time}\n"
                f"❌ *Status:* ABSENT\n\n"
                f"Please ensure your ward attends regular sessions. For queries, please contact the college administration."
            )

            # Generate direct WhatsApp Web / API click link
            encoded_text = urllib.parse.quote(message_text)
            clean_phone = "".join(c for c in str(parent_phone) if c.isdigit())
            if len(clean_phone) == 10:
                clean_phone = "91" + clean_phone

            whatsapp_url = f"https://api.whatsapp.com/send?phone={clean_phone}&text={encoded_text}"
            whatsapp_web_url = f"https://web.whatsapp.com/send?phone={clean_phone}&text={encoded_text}"

            # Attempt automatic API dispatch if configured
            dispatch_result = send_whatsapp_direct(clean_phone, message_text)

            alerts.append({
                "student_id": s_id,
                "roll_no": roll_no,
                "student_name": student_name,
                "parent_name": parent_name,
                "parent_phone": clean_phone,
                "message": message_text,
                "whatsapp_url": whatsapp_url,
                "whatsapp_web_url": whatsapp_web_url,
                "dispatch_status": dispatch_result
            })

        return jsonify({
            "success": True,
            "message": f"Generated WhatsApp alerts for {len(alerts)} absent students.",
            "dispatched_count": len(alerts),
            "alerts": alerts
        }), 200

    except Exception as e:
        print(f"Error generating WhatsApp alerts: {e}")
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/api/batch-send-whatsapp", methods=["POST"])
def batch_send_whatsapp():
    """
    1-Click batch trigger: Dispatches WhatsApp messages to all absent parents simultaneously.
    """
    try:
        data = request.get_json(silent=True) or {}
        subject_id = data.get("subject_id")
        session_type = data.get("session_type") or "Lecture"
        lecture_id = data.get("lecture_id")
        practical_id = data.get("practical_id")
        teacher_name = data.get("teacher_name") or "Prof. Faculty"
        attendance_date = data.get("attendance_date")
        lecture_time = data.get("lecture_time") or "Regular Class Hours"

        if not subject_id or not attendance_date:
            return jsonify({"success": False, "message": "Subject and Date are required"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT subject_name FROM subjects WHERE id = %s;", (subject_id,))
        sub_row = cursor.fetchone()
        subject_name = sub_row[0] if sub_row else "Selected Subject"

        session_label = "Theory Lecture"
        session_item_name = ""

        if session_type == "Practical":
            session_label = "Practical Lab Session"
            cursor.execute("SELECT practical_name, teacher_name FROM practicals WHERE id = %s;", (practical_id,))
            prac_row = cursor.fetchone()
            if prac_row:
                session_item_name = prac_row[0]
                teacher_name = prac_row[1] or teacher_name
            else:
                session_item_name = "Practical Session"

            cursor.execute("""
                SELECT s.id, s.roll_no, s.student_name, s.parent_phone, s.parent_name, s.department
                FROM students s
                JOIN attendance a ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.practical_id = %s AND a.attendance_date = %s AND a.status = 'Absent' AND a.session_type = 'Practical'
                ORDER BY CASE WHEN s.roll_no ~ '^[0-9]+$' THEN CAST(s.roll_no AS INTEGER) ELSE 999999 END;
            """, (subject_id, practical_id, attendance_date))
        else:
            cursor.execute("SELECT lecture_name FROM lectures WHERE id = %s;", (lecture_id,))
            lec_row = cursor.fetchone()
            session_item_name = lec_row[0] if lec_row else "Selected Lecture"

            cursor.execute("""
                SELECT s.id, s.roll_no, s.student_name, s.parent_phone, s.parent_name, s.department
                FROM students s
                JOIN attendance a ON a.student_id = s.id
                WHERE a.subject_id = %s AND a.lecture_id = %s AND a.attendance_date = %s AND a.status = 'Absent' AND (a.session_type = 'Lecture' OR a.session_type IS NULL)
                ORDER BY CASE WHEN s.roll_no ~ '^[0-9]+$' THEN CAST(s.roll_no AS INTEGER) ELSE 999999 END;
            """, (subject_id, lecture_id, attendance_date))

        absent_students = cursor.fetchall()
        cursor.close()
        conn.close()

        if not absent_students:
            return jsonify({
                "success": True,
                "message": f"No absent students found for this {session_type.lower()} session.",
                "sent_count": 0,
                "results": []
            }), 200

        results = []
        for s in absent_students:
            s_id, roll_no, student_name, parent_phone, parent_name, dept = s
            parent_phone = parent_phone or "919800000000"

            message_text = (
                f"🚨 *ATTENDANCE ALERT - ABSENT NOTIFICATION*\n\n"
                f"Dear Parent,\n"
                f"This is an automated notification from the Attendance Department.\n\n"
                f"👤 *Student:* {student_name}\n"
                f"🔢 *Roll No:* {roll_no}\n"
                f"🏢 *Department:* {dept or 'ECE'}\n"
                f"📚 *Subject:* {subject_name}\n"
                f"🔬 *Session:* {session_label}\n"
                f"📖 *Topic:* {session_item_name}\n"
                f"👨‍🏫 *Faculty / Teacher:* {teacher_name}\n"
                f"📅 *Date:* {attendance_date}\n"
                f"⏰ *Time:* {lecture_time}\n"
                f"❌ *Status:* ABSENT\n\n"
                f"Please ensure your ward attends regular sessions. For queries, please contact the college administration."
            )

            clean_phone = "".join(c for c in str(parent_phone) if c.isdigit())
            if len(clean_phone) == 10:
                clean_phone = "91" + clean_phone

            status_res = send_whatsapp_direct(clean_phone, message_text)
            results.append({
                "student_id": s_id,
                "roll_no": roll_no,
                "student_name": student_name,
                "parent_phone": clean_phone,
                "status": status_res
            })

        return jsonify({
            "success": True,
            "message": f"🚀 Successfully dispatched WhatsApp alerts to {len(results)} parents at once!",
            "sent_count": len(results),
            "results": results
        }), 200

    except Exception as e:
        print(f"Error in batch WhatsApp dispatch: {e}")
        return jsonify({"success": False, "message": str(e)}), 500



@app.route("/submit-attendance", methods=["POST"])
def submit_attendance():
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({
                "success": False,
                "message": "Invalid JSON payload provided."
            }), 400

        subject_id = data.get("subject_id")
        lecture_id = data.get("lecture_id")
        attendance_date = data.get("attendance_date")
        attendance_records = data.get("attendance")

        # Validate required fields
        if not subject_id or not lecture_id or not attendance_date:
            return jsonify({
                "success": False,
                "message": "Subject, lecture, and date are required."
            }), 400

        if not attendance_records or not isinstance(attendance_records, list) or len(attendance_records) == 0:
            return jsonify({
                "success": False,
                "message": "At least one student attendance record is required."
            }), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if attendance already exists for this subject, lecture and date
        cursor.execute("""
            SELECT 1 FROM attendance
            WHERE subject_id = %s AND lecture_id = %s AND attendance_date = %s
            LIMIT 1;
        """, (subject_id, lecture_id, attendance_date))

        existing = cursor.fetchone()
        if existing:
            cursor.close()
            conn.close()
            return jsonify({
                "success": False,
                "message": "Attendance for this lecture has already been submitted."
            }), 409

        # Insert records within transaction
        try:
            for item in attendance_records:
                student_id = item.get("student_id")
                status = item.get("status")

                if not student_id or not status:
                    conn.rollback()
                    cursor.close()
                    conn.close()
                    return jsonify({
                        "success": False,
                        "message": "All student attendance statuses must be selected."
                    }), 400

                cursor.execute("""
                    INSERT INTO attendance (student_id, subject_id, lecture_id, status, attendance_date)
                    VALUES (%s, %s, %s, %s, %s);
                """, (student_id, subject_id, lecture_id, status, attendance_date))

            conn.commit()
            cursor.close()
            conn.close()

            return jsonify({
                "success": True,
                "message": "Attendance submitted successfully!"
            }), 200

        except psycopg2.IntegrityError as ie:
            conn.rollback()
            cursor.close()
            conn.close()
            return jsonify({
                "success": False,
                "message": "Attendance for this lecture has already been submitted."
            }), 409

    except Exception as e:
        print(f"Error submitting attendance: {e}")
        return jsonify({
            "success": False,
            "message": "Unable to save attendance. Please try again."
        }), 500


@app.route("/attendance-records", methods=["GET"])
def get_attendance_records():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT 
                a.id,
                s.roll_no,
                s.student_name,
                sub.subject_name,
                l.lecture_name,
                a.status,
                TO_CHAR(a.attendance_date, 'YYYY-MM-DD') as attendance_date,
                TO_CHAR(a.created_at, 'YYYY-MM-DD HH24:MI:SS') as created_at
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            JOIN subjects sub ON a.subject_id = sub.id
            JOIN lectures l ON a.lecture_id = l.id
            ORDER BY a.attendance_date DESC, a.created_at DESC, 
                     CASE WHEN s.roll_no ~ '^[0-9]+$' THEN CAST(s.roll_no AS INTEGER) ELSE 999999 END;
        """)

        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        records = []
        for r in rows:
            records.append({
                "id": r[0],
                "roll_no": r[1],
                "student_name": r[2],
                "subject_name": r[3],
                "lecture_name": r[4],
                "status": r[5],
                "attendance_date": r[6],
                "created_at": r[7]
            })

        return jsonify(records), 200
    except Exception as e:
        print(f"Error fetching attendance records: {e}")
        return jsonify({"error": "Unable to fetch records"}), 500


@app.route("/query-editor")
@app.route("/sql")
@teacher_required
def query_editor():
    return render_template("query_editor.html")


@app.route("/api/db-schema", methods=["GET"])
def get_db_schema():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Get user tables
        cursor.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            ORDER BY table_name;
        """)
        tables = [r[0] for r in cursor.fetchall()]

        schema = []
        for tbl in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {tbl};")
            count = cursor.fetchone()[0]

            cursor.execute("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = %s
                ORDER BY ordinal_position;
            """, (tbl,))
            cols = [{
                "column_name": c[0],
                "data_type": c[1],
                "is_nullable": c[2]
            } for c in cursor.fetchall()]

            schema.append({
                "table_name": tbl,
                "row_count": count,
                "columns": cols
            })

        cursor.close()
        conn.close()
        return jsonify(schema), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/run-query", methods=["POST"])
def run_sql_query():
    data = request.get_json(silent=True) or {}
    query_str = (data.get("query") or "").strip()

    if not query_str:
        return jsonify({"success": False, "error": "No SQL query provided."}), 400

    conn = None
    try:
        conn = get_db_connection()
        conn.autocommit = True
        cursor = conn.cursor()

        cursor.execute(query_str)

        # Check if query produced a result set (like SELECT)
        if cursor.description:
            columns = [desc[0] for desc in cursor.description]
            raw_rows = cursor.fetchall()

            rows = []
            for row in raw_rows:
                row_dict = {}
                for idx, col in enumerate(columns):
                    val = row[idx]
                    # Format datetime/date types for clean JSON
                    if hasattr(val, "isoformat"):
                        row_dict[col] = val.isoformat()
                    else:
                        row_dict[col] = val
                rows.append(row_dict)

            cursor.close()
            conn.close()

            return jsonify({
                "success": True,
                "type": "select",
                "columns": columns,
                "rows": rows
            }), 200
        else:
            # Query did not produce rows (INSERT, UPDATE, DELETE, TRUNCATE, ALTER, etc.)
            rowcount = cursor.rowcount
            cursor.close()
            conn.close()

            return jsonify({
                "success": True,
                "type": "dml",
                "rowcount": rowcount if rowcount >= 0 else 0
            }), 200

    except Exception as e:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400


@app.route("/api/attendance/notify-defaulters", methods=["POST"])
def notify_defaulters():
    """
    Calculates monthly attendance per student per subject, filters defaulters (< 75%),
    and dispatches low attendance notification emails via SMTP.
    """
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        from datetime import datetime

        data = request.get_json(silent=True) or {}
        year = data.get("year") or datetime.now().year
        month = data.get("month") or datetime.now().month

        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
            SELECT 
                s.id AS student_id,
                s.roll_no,
                s.student_name,
                COALESCE(s.email, CONCAT('student', s.roll_no, '@college.edu')) AS recipient_email,
                s.parent_name,
                sub.id AS subject_id,
                sub.subject_name,
                COUNT(a.id) AS total_lectures,
                COUNT(CASE WHEN a.status = 'Present' THEN 1 END) AS attended_lectures,
                ROUND(
                    (COUNT(CASE WHEN a.status = 'Present' THEN 1 END)::numeric / NULLIF(COUNT(a.id), 0)::numeric) * 100.0, 
                    2
                ) AS attendance_percentage
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            JOIN subjects sub ON a.subject_id = sub.id
            WHERE 
                EXTRACT(YEAR FROM a.attendance_date) = %s
                AND EXTRACT(MONTH FROM a.attendance_date) = %s
            GROUP BY s.id, s.roll_no, s.student_name, s.email, s.parent_name, sub.id, sub.subject_name
            HAVING 
                ((COUNT(CASE WHEN a.status = 'Present' THEN 1 END)::numeric / NULLIF(COUNT(a.id), 0)::numeric) * 100.0) < 75.0
            ORDER BY attendance_percentage ASC, s.roll_no;
        """

        cursor.execute(query, (int(year), int(month)))
        defaulters = cursor.fetchall()
        cursor.close()
        conn.close()

        if not defaulters:
            return jsonify({
                "success": True,
                "message": "No students below 75% attendance found for the selected month.",
                "count": 0,
                "defaulters": []
            }), 200

        gmail_user = (os.getenv("GMAIL_USER") or "").strip()
        gmail_pass = (os.getenv("GMAIL_APP_PASSWORD") or "").replace(" ", "").strip()

        results = []
        month_name = datetime(int(year), int(month), 1).strftime('%B %Y')

        for d in defaulters:
            s_id, roll_no, student_name, recipient_email, parent_name, sub_id, subject_name, total_lec, attended_lec, att_pct = d

            email_body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; color: #1e293b; max-width: 600px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 8px;">
                <div style="background: #dc2626; color: white; padding: 18px; text-align: center;">
                    <h2 style="margin: 0;">🚨 LOW ATTENDANCE WARNING (&lt; 75%)</h2>
                    <p style="margin: 4px 0 0 0; font-size: 13px;">Official College Academic Notice &bull; {month_name}</p>
                </div>
                <div style="padding: 24px;">
                    <p>Dear <strong>{student_name}</strong> (Parent: <strong>{parent_name or 'Parent/Guardian'}</strong>),</p>
                    <p>Your current attendance in <strong>{subject_name}</strong> has fallen below the mandatory <strong>75%</strong> requirement.</p>
                    
                    <div style="background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 16px; margin: 16px 0;">
                        <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                            <tr><td><strong>Roll No:</strong></td><td style="text-align: right;">{roll_no}</td></tr>
                            <tr><td><strong>Subject:</strong></td><td style="text-align: right;">{subject_name}</td></tr>
                            <tr><td><strong>Total Lectures:</strong></td><td style="text-align: right;">{total_lec}</td></tr>
                            <tr><td><strong>Attended Lectures:</strong></td><td style="text-align: right;">{attended_lec}</td></tr>
                            <tr style="border-top: 2px solid #e2e8f0; color: #dc2626;">
                                <td><strong>Current Attendance:</strong></td>
                                <td style="text-align: right; font-weight: bold; font-size: 17px;">{att_pct}%</td>
                            </tr>
                        </table>
                    </div>
                    <div style="background: #fef2f2; border-left: 4px solid #ef4444; padding: 12px;">
                        <p style="margin: 0; color: #991b1b; font-size: 13px;">
                            ⚠️ <strong>Action Required:</strong> Students with attendance below 75% will not be granted exam hall tickets as per university regulations.
                        </p>
                    </div>
                </div>
            </body>
            </html>
            """

            status = "ready"
            if gmail_user and gmail_pass:
                try:
                    msg = MIMEMultipart("alternative")
                    msg["Subject"] = f"🚨 Urgent: Low Attendance Warning for {subject_name} ({att_pct}%)"
                    msg["From"] = gmail_user
                    msg["To"] = recipient_email
                    msg.attach(MIMEText(email_body, "html"))

                    server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=5)
                    server.login(gmail_user, gmail_pass)
                    server.sendmail(gmail_user, recipient_email, msg.as_string())
                    server.quit()
                    status = "sent"
                except Exception as mail_err:
                    err_str = str(mail_err)
                    if "535" in err_str or "BadCredentials" in err_str:
                        status = "failed: Gmail App Password invalid or generated for wrong account"
                    elif "timeout" in err_str.lower():
                        status = "failed: SMTP connection timed out"
                    else:
                        status = f"failed: {err_str}"
            else:
                status = "prepared (configure GMAIL_USER & GMAIL_APP_PASSWORD in .env)"

            results.append({
                "student_id": s_id,
                "roll_no": roll_no,
                "student_name": student_name,
                "subject_name": subject_name,
                "total_lectures": total_lec,
                "attended_lectures": attended_lec,
                "attendance_percentage": float(att_pct),
                "recipient_email": recipient_email,
                "status": status
            })

        return jsonify({
            "success": True,
            "message": f"Found {len(results)} student subject defaulters with < 75% attendance.",
            "count": len(results),
            "defaulters": results
        }), 200

    except Exception as e:
        print(f"Error notifying defaulters: {e}")
        return jsonify({"success": False, "message": str(e)}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5001"))
    print(f"Starting Live Attendance System on http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=True)
