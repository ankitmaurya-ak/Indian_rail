from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify, g
from flask_login import login_user, logout_user, login_required, current_user

from extensions import limiter
from models import db, User, Admin, SavedPassenger
from routes.helpers import generate_captcha, verify_captcha, passenger_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/refresh-captcha")
@limiter.limit("30 per minute")
def refresh_captcha():
    return jsonify({"question": generate_captcha()})


@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("15 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.admin_dashboard") if g.is_admin else url_for("booking.index"))

    if request.method == "POST":
        if not verify_captcha(request.form.get("captcha_answer", "")):
            flash("Incorrect security captcha answer. Please try again.", "danger")
            return render_template("passenger/login.html", captcha_question=generate_captcha())

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Welcome back, " + user.full_name + "!", "success")
            return redirect(request.args.get("next") or url_for("booking.index"))
        flash("Invalid username or password.", "danger")

    return render_template("passenger/login.html", captcha_question=generate_captcha())


@auth_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("admin.admin_dashboard") if g.is_admin else url_for("booking.index"))

    if request.method == "POST":
        if not verify_captcha(request.form.get("captcha_answer", "")):
            flash("Incorrect security captcha answer. Please try again.", "danger")
            return render_template("passenger/register.html", captcha_question=generate_captcha())

        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        mobile = request.form.get("mobile", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("passenger/register.html", captcha_question=generate_captcha())

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash("Username or email already exists.", "danger")
            return render_template("passenger/register.html", captcha_question=generate_captcha())

        user = User(username=username, full_name=full_name, email=email, mobile=mobile)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash("Registration successful! Please login.", "success")
        return redirect(url_for("auth.login"))

    return render_template("passenger/register.html", captcha_question=generate_captcha())


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def forgot_password():
    if request.method == "POST":
        if not verify_captcha(request.form.get("captcha_answer", "")):
            flash("Incorrect security captcha answer.", "danger")
            return render_template("passenger/forgot_password.html", captcha_question=generate_captcha())

        username_or_email = request.form.get("identifier", "").strip()
        mobile = request.form.get("mobile", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(new_password) < 6 or new_password != confirm_password:
            flash("Passwords must match and be at least 6 characters.", "danger")
            return render_template("passenger/forgot_password.html", captcha_question=generate_captcha())

        user = User.query.filter(
            (User.username == username_or_email) | (User.email == username_or_email)
        ).first()
        if not user or user.mobile != mobile:
            flash("No matching passenger account found for that identifier and mobile number.", "danger")
            return render_template("passenger/forgot_password.html", captcha_question=generate_captcha())

        user.set_password(new_password)
        db.session.commit()
        flash("Password reset successfully! Please sign in with your new password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("passenger/forgot_password.html", captcha_question=generate_captcha())


@auth_bp.route("/profile", methods=["GET", "POST"])
@passenger_required
def profile():
    if request.method == "POST":
        action = request.form.get("action", "update_profile")
        if action == "update_profile":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip()
            mobile = request.form.get("mobile", "").strip()

            existing = User.query.filter(User.email == email, User.id != current_user.id).first()
            if existing:
                flash("Another account is already using that email address.", "danger")
                return redirect(url_for("auth.profile"))

            current_user.full_name = full_name or current_user.full_name
            current_user.email = email or current_user.email
            current_user.mobile = mobile or current_user.mobile
            db.session.commit()
            flash("Profile details updated successfully.", "success")

        elif action == "change_password":
            curr_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            if not current_user.check_password(curr_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 6 or new_pw != confirm_pw:
                flash("New passwords must match and be at least 6 characters.", "danger")
            else:
                current_user.set_password(new_pw)
                db.session.commit()
                flash("Password changed successfully.", "success")

        elif action == "add_saved_pax":
            sp_name = request.form.get("sp_name", "").strip()
            sp_age = request.form.get("sp_age", type=int)
            sp_gender = request.form.get("sp_gender", "").strip()
            sp_berth = request.form.get("sp_berth", "No Preference").strip()
            if not sp_name or not sp_age or not sp_gender:
                flash("Name, age, and gender are required.", "danger")
            elif sp_age < 1 or sp_age > 120:
                flash("Age must be between 1 and 120.", "danger")
            elif sp_gender not in ("Male", "Female", "Other"):
                flash("Invalid gender value.", "danger")
            elif len(current_user.saved_passengers) >= 10:
                flash("Maximum 10 saved passengers allowed.", "warning")
            else:
                sp = SavedPassenger(
                    user_id=current_user.id,
                    name=sp_name[:120],
                    age=sp_age,
                    gender=sp_gender,
                    berth_preference=sp_berth,
                )
                db.session.add(sp)
                db.session.commit()
                flash(f"Saved co-traveler '{sp_name}' added successfully.", "success")

        elif action == "delete_saved_pax":
            sp_id = request.form.get("sp_id", type=int)
            sp = SavedPassenger.query.filter_by(id=sp_id, user_id=current_user.id).first()
            if sp:
                db.session.delete(sp)
                db.session.commit()
                flash(f"Removed saved passenger '{sp.name}'.", "success")
            else:
                flash("Saved passenger not found.", "danger")

        return redirect(url_for("auth.profile"))

    saved_passengers = current_user.saved_passengers
    return render_template("passenger/profile.html", saved_passengers=saved_passengers)


@auth_bp.route("/admin/login", methods=["GET", "POST"])
@limiter.limit("12 per minute")
def admin_login():
    if current_user.is_authenticated and g.is_admin:
        return redirect(url_for("admin.admin_dashboard"))

    if request.method == "POST":
        if not verify_captcha(request.form.get("captcha_answer", "")):
            flash("Incorrect security captcha answer. Please try again.", "danger")
            return render_template("admin/login.html", captcha_question=generate_captcha())

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(password):
            login_user(admin)
            flash("Welcome, " + admin.full_name + "!", "success")
            return redirect(url_for("admin.admin_dashboard"))
        flash("Invalid admin credentials.", "danger")

    return render_template("admin/login.html", captcha_question=generate_captcha())


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("booking.index"))
