from flask import Flask, render_template, request, redirect, url_for, Response, send_from_directory, jsonify, flash
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import login_user, logout_user, login_required, current_user
import qrcode
import os

from config import Config
from extensions import db, login_manager
from models import User, Event, Registration


# =====================
# APP FACTORY
# =====================
def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "login"

    with app.app_context():
        db.create_all()

    return app


app = create_app()


# =====================
# LOGIN MANAGER
# =====================
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# =====================
# AUTH ROUTES
# =====================
@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    login_failed = False
    if request.method == "POST":
        user = User.query.filter_by(email=request.form["email"]).first()
        if user and check_password_hash(user.password, request.form["password"]):
            login_user(user)
            return redirect(url_for("dashboard"))
        else:
            login_failed = True
    return render_template("login.html", login_failed=login_failed)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        existing = User.query.filter_by(email=request.form["email"]).first()
        if existing:
            return render_template("register.html", error="Email already registered. Please login.")

        user = User(
            name       = request.form.get("name", "").strip(),
            email      = request.form.get("email", "").strip(),
            password   = generate_password_hash(request.form.get("password", "")),
            role       = "user",
            phone      = request.form.get("phone", "").strip(),
            department = request.form.get("department", "").strip()
        )
        db.session.add(user)
        db.session.commit()
        return redirect(url_for("login"))
    return render_template("register.html", error=None)


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# =====================
# EVENT CRUD (ADMIN)
# =====================
@app.route("/create_event", methods=["GET", "POST"])
@login_required
def create_event():
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        event = Event(
            title       = request.form["title"],
            description = request.form["description"],
            date        = request.form["date"],
            time        = request.form["time"],
            location    = request.form["location"]
        )
        db.session.add(event)
        db.session.commit()
        return redirect(url_for("view_events"))

    return render_template("create_event.html")


@app.route("/edit_event/<int:event_id>", methods=["GET", "POST"])
@login_required
def edit_event(event_id):
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    event = Event.query.get_or_404(event_id)

    if request.method == "POST":
        event.title       = request.form["title"]
        event.description = request.form["description"]
        event.date        = request.form["date"]
        event.time        = request.form["time"]
        event.location    = request.form["location"]
        db.session.commit()
        return redirect(url_for("view_events"))

    return render_template("edit_event.html", event=event)


@app.route("/delete_event/<int:event_id>")
@login_required
def delete_event(event_id):
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    event = Event.query.get_or_404(event_id)
    Registration.query.filter_by(event_id=event_id).delete()
    db.session.delete(event)
    db.session.commit()
    return redirect(url_for("view_events"))


@app.route("/events")
@login_required
def view_events():
    events = Event.query.all()
    return render_template("events.html", events=events)


# =====================
# EVENT REGISTRATION + QR
# =====================
@app.route("/register_event/<int:event_id>")
@login_required
def register_event(event_id):
    if current_user.role != "user":
        return redirect(url_for("view_events"))

    existing = Registration.query.filter_by(
        user_id=current_user.id,
        event_id=event_id
    ).first()

    if existing:
        return redirect(url_for("my_registrations"))

    event = Event.query.get_or_404(event_id)

    # QR data encode karo (chhota aur simple data = scan karna asaan)
    qr_data = (
        f"user:{current_user.id}"
        f"-event:{event_id}"
    )
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=12,
        border=4,
    )
    qr.add_data(qr_data)
    qr.make(fit=True)
    qr = qr.make_image(fill_color="black", back_color="white")

    # QR codes folder app ke andar banao (absolute path)
    qr_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qr_codes")
    os.makedirs(qr_dir, exist_ok=True)
    qr_filename = f"user{current_user.id}_event{event_id}.png"
    qr_filepath = os.path.join(qr_dir, qr_filename)
    qr.save(qr_filepath)

    registration = Registration(
        user_id    = current_user.id,
        event_id   = event_id,
        qr_code    = qr_filename   # sirf filename store karo
    )
    db.session.add(registration)
    db.session.commit()

    return redirect(url_for("my_registrations"))


@app.route("/my_registrations")
@login_required
def my_registrations():
    if current_user.role != "user":
        return redirect(url_for("dashboard"))

    registrations = Registration.query.filter_by(user_id=current_user.id).all()

    reg_with_events = []
    for reg in registrations:
        event = Event.query.get(reg.event_id)
        reg_with_events.append({"reg": reg, "event": event})

    return render_template("my_registrations.html", reg_with_events=reg_with_events)


@app.route("/qr_codes/<path:filename>")
@login_required
def qr_codes(filename):
    qr_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qr_codes")
    return send_from_directory(qr_dir, filename)


# =====================
# PARTICIPANT MANAGEMENT
# =====================
@app.route("/event_participants/<int:event_id>")
@login_required
def event_participants(event_id):
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    event         = Event.query.get_or_404(event_id)
    registrations = Registration.query.filter_by(event_id=event_id).all()

    # User details bhi attach karo
    reg_with_users = []
    for reg in registrations:
        user = User.query.get(reg.user_id)
        reg_with_users.append({"reg": reg, "user": user})

    all_users = User.query.filter_by(role="user").all()

    return render_template(
        "event_participants.html",
        event=event,
        reg_with_users=reg_with_users,
        all_users=all_users
    )


@app.route("/remove_participant/<int:reg_id>")
@login_required
def remove_participant(reg_id):
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    registration = Registration.query.get_or_404(reg_id)
    event_id     = registration.event_id
    db.session.delete(registration)
    db.session.commit()
    return redirect(url_for("event_participants", event_id=event_id))


@app.route("/add_participant/<int:event_id>", methods=["POST"])
@login_required
def add_participant(event_id):
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    user_id  = int(request.form["user_id"])
    existing = Registration.query.filter_by(user_id=user_id, event_id=event_id).first()

    if not existing:
        reg = Registration(user_id=user_id, event_id=event_id, attendance="Absent")
        db.session.add(reg)
        db.session.commit()

    return redirect(url_for("event_participants", event_id=event_id))


# =====================
# PARTICIPANT INFO API (scanner ke liye)
# =====================
@app.route("/api/participant_info")
@login_required
def participant_info():
    if current_user.role != "admin":
        return jsonify({"error": "Access Denied"}), 403

    user_id  = request.args.get("user_id",  type=int)
    event_id = request.args.get("event_id", type=int)

    if not user_id or not event_id:
        return jsonify({"error": "user_id aur event_id zaroori hain"}), 400

    user  = User.query.get(user_id)
    event = Event.query.get(event_id)
    reg   = Registration.query.filter_by(user_id=user_id, event_id=event_id).first()

    if not user:
        return jsonify({"error": f"User ID {user_id} nahi mila"}), 404
    if not event:
        return jsonify({"error": f"Event ID {event_id} nahi mila"}), 404
    if not reg:
        return jsonify({"error": "Is user ki is event mein registration nahi hai"}), 404

    return jsonify({
        "name":           user.name,
        "email":          user.email,
        "phone":          user.phone      or "—",
        "department":     user.department or "—",
        "event_title":    event.title,
        "event_date":     event.date,
        "event_time":     event.time,
        "event_location": event.location,
        "attendance":     reg.attendance,
        "reg_id":         reg.id
    })


# =====================
# ATTENDANCE
# =====================
@app.route("/mark_attendance", methods=["GET", "POST"])
@login_required
def mark_attendance():
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    message      = ""
    message_type = ""

    if request.method == "POST":
        try:
            qr_data = request.form["qr_data"]
            parts    = qr_data.split("-")
            user_id  = int(parts[0].split(":")[1])
            event_id = int(parts[1].split(":")[1])

            registration = Registration.query.filter_by(
                user_id=user_id,
                event_id=event_id
            ).first()

            if not registration:
                message      = "Invalid QR Code — Registration nahi mili"
                message_type = "error"
            elif registration.attendance == "Present":
                message      = "Attendance already marked as Present"
                message_type = "already"
            else:
                registration.attendance = "Present"
                db.session.commit()
                message      = "Attendance marked successfully!"
                message_type = "success"

        except Exception as e:
            message      = "Invalid QR format — Please scan a valid QR code"
            message_type = "error"

    return render_template("mark_attendance.html", message=message, message_type=message_type)


# =====================
# ATTENDANCE REPORT
# =====================
@app.route("/attendance_report")
@login_required
def attendance_report():
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    registrations = Registration.query.all()

    # Attach user and event details
    report_data = []
    for reg in registrations:
        user  = User.query.get(reg.user_id)
        event = Event.query.get(reg.event_id)
        report_data.append({"reg": reg, "user": user, "event": event})

    return render_template("attendance_report.html", report_data=report_data)


@app.route("/attendance_report/download")
@login_required
def download_attendance_report():
    if current_user.role != "admin":
        return redirect(url_for("dashboard"))

    registrations = Registration.query.all()

    rows = ["User ID,User Name,Email,Department,Event ID,Event Title,Event Date,Attendance\n"]
    for reg in registrations:
        user  = User.query.get(reg.user_id)
        event = Event.query.get(reg.event_id)
        uname  = user.name       if user  else "Unknown"
        uemail = user.email      if user  else "Unknown"
        udept  = user.department if user  else "Unknown"
        etitle = event.title     if event else "Unknown"
        edate  = event.date      if event else "Unknown"
        rows.append(f"{reg.user_id},{uname},{uemail},{udept},{reg.event_id},{etitle},{edate},{reg.attendance}\n")

    csv_data = "".join(rows)

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=attendance_report.csv"}
    )


# =====================
# RUN
# =====================
if __name__ == "__main__":
    import os, ssl

    cert_file = "cert.pem"
    key_file  = "key.pem"

    # Auto-generate a self-signed cert if not present
    if not (os.path.exists(cert_file) and os.path.exists(key_file)):
        try:
            from cryptography import x509
            from cryptography.x509.oid import NameOID
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import rsa
            import datetime, ipaddress

            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = issuer = x509.Name([
                x509.NameAttribute(NameOID.COMMON_NAME, u"localhost"),
            ])
            cert = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(issuer)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(datetime.datetime.utcnow())
                .not_valid_after(datetime.datetime.utcnow() + datetime.timedelta(days=3650))
                .add_extension(
                    x509.SubjectAlternativeName([
                        x509.DNSName(u"localhost"),
                        x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
                    ]),
                    critical=False,
                )
                .sign(key, hashes.SHA256())
            )
            with open(cert_file, "wb") as f:
                f.write(cert.public_bytes(serialization.Encoding.PEM))
            with open(key_file, "wb") as f:
                f.write(key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.TraditionalOpenSSL,
                    serialization.NoEncryption(),
                ))
            print("✅ SSL certificate generated (cert.pem / key.pem)")
        except ImportError:
            print("⚠️  'cryptography' package not found. Running on HTTP (camera may not work on non-localhost).")
            print("    Install it with:  pip install cryptography")
            app.run(debug=True, host="0.0.0.0", port=5000)
            raise SystemExit

    print("🔒 Starting on HTTPS — open: https://localhost:5000")
    print("   (Browser will show a security warning for self-signed cert — click 'Advanced → Proceed')")
    app.run(debug=True, host="0.0.0.0", port=5000, ssl_context=(cert_file, key_file))
