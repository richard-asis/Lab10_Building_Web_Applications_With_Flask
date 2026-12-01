from flask import Flask, render_template, redirect, url_for, request, flash
from flask_login import (
    LoginManager, login_user, login_required,
    logout_user, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from forms import RegisterForm, LoginForm
from models import db, User, Student
import os
import uuid

# APPLICATION CONFIGURATION
app = Flask(__name__, instance_relative_config=True)

app.config['SECRET_KEY'] = 'my-secret-key'

app.config['SQLALCHEMY_DATABASE_URI'] = (
    'sqlite:///' + os.path.join(app.instance_path, 'app.db')
)

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# PROFILE IMAGE SETTINGS
UPLOAD_FOLDER = os.path.join(app.static_folder, 'uploads')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 3 * 1024 * 1024

os.makedirs(app.instance_path, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# DATABASE
db.init_app(app)

# LOGIN MANAGER
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# IMAGE VALIDATION
def allowed_file(filename, mimetype, image_data):

    if '.' not in filename:
        return False

    extension = filename.rsplit('.', 1)[1].lower()

    allowed_types = {
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png'
    }

    if extension not in ALLOWED_EXTENSIONS:
        return False

    if mimetype != allowed_types[extension]:
        return False

    if extension in {'jpg', 'jpeg'}:
        return image_data.startswith(b'\xff\xd8\xff')

    if extension == 'png':
        return image_data.startswith(b'\x89PNG\r\n\x1a\n')

    return False


# USER LOADER
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# HOME
@app.route('/')
def home():
    return render_template('home.html')


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/contact')
def contact():
    return render_template('contact.html')


# REGISTRATION
@app.route('/register', methods=['GET', 'POST'])
def register():

    form = RegisterForm()

    if form.validate_on_submit():

        existing_user = User.query.filter_by(
            email=form.email.data
        ).first()

        if existing_user:
            flash('Email already registered.')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(
            form.password.data
        )

        user = User(
            email=form.email.data,
            password=hashed_password,
            role='viewer'
        )

        db.session.add(user)
        db.session.commit()

        flash('Registration successful!')
        return redirect(url_for('login'))

    return render_template('register.html', form=form)


# LOGIN
@app.route('/login', methods=['GET', 'POST'])
def login():

    form = LoginForm()

    if form.validate_on_submit():

        user = User.query.filter_by(
            email=form.email.data
        ).first()

        if user and check_password_hash(
            user.password, form.password.data
        ):

            login_user(user)

            flash('Login successful!')
            return redirect(url_for('students'))

        flash('Invalid email or password.')

    return render_template('login.html', form=form)


# LOGOUT
@app.route('/logout')
@login_required
def logout():

    logout_user()

    flash('You have been logged out.')

    return redirect(url_for('home'))


# VIEW STUDENTS
@app.route('/students')
@login_required
def students():

    all_students = Student.query.order_by(
        Student.full_name
    ).all()

    return render_template(
        'students.html',
        students=all_students
    )


# ADD STUDENT - ADMIN ONLY
@app.route('/add_student', methods=['POST'])
@login_required
def add_student():

    if current_user.role != 'admin':
        flash('Permission denied! Admin access required.')
        return redirect(url_for('students'))

    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()

    if not name or not email:
        flash('Please complete all student fields.')
        return redirect(url_for('students'))

    existing_student = Student.query.filter_by(
        email=email
    ).first()

    if existing_student:
        flash('Student email already exists.')
        return redirect(url_for('students'))

    student = Student(
        full_name=name,
        email=email
    )

    db.session.add(student)
    db.session.commit()

    flash('Student added successfully!')

    return redirect(url_for('students'))


# DELETE STUDENT - ADMIN ONLY
@app.route('/delete_student/<int:id>', methods=['POST'])
@login_required
def delete_student(id):

    if current_user.role != 'admin':
        flash('Permission denied! Admin access required.')
        return redirect(url_for('students'))

    student = Student.query.get_or_404(id)

    db.session.delete(student)
    db.session.commit()

    flash('Student deleted successfully!')

    return redirect(url_for('students'))


# PROFILE MANAGEMENT
@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():

    if request.method == 'POST':

        display_name = request.form.get(
            'display_name', ''
        ).strip()

        image = request.files.get('image')

        if not display_name:
            flash('Please enter your display name.')
            return redirect(url_for('profile'))

        current_user.display_name = display_name

        saved_image_path = None

        if image and image.filename:

            image_data = image.read()

            if not allowed_file(
                image.filename,
                image.mimetype,
                image_data
            ):
                flash(
                    'Invalid image. Only valid JPG, JPEG, and PNG files are allowed.'
                )
                return redirect(url_for('profile'))

            safe_filename = secure_filename(image.filename)

            if not safe_filename:
                flash('Invalid image filename.')
                return redirect(url_for('profile'))

            extension = safe_filename.rsplit('.', 1)[1].lower()

            filename = (
                f"user_{current_user.id}_{uuid.uuid4().hex}.{extension}"
            )

            saved_image_path = os.path.join(
                app.config['UPLOAD_FOLDER'],
                filename
            )

            try:

                with open(saved_image_path, 'wb') as file:
                    file.write(image_data)

                current_user.image_filename = filename

                db.session.commit()

            except Exception:

                db.session.rollback()

                if saved_image_path and os.path.exists(saved_image_path):
                    os.remove(saved_image_path)

                flash('Unable to update profile. Please try again.')
                return redirect(url_for('profile'))

        else:

            try:
                db.session.commit()

            except Exception:

                db.session.rollback()

                flash('Unable to update profile. Please try again.')
                return redirect(url_for('profile'))

        flash('Profile updated successfully!')

        return redirect(url_for('profile'))

    return render_template(
        'profile.html',
        user=current_user
    )


# 404 ERROR
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


# RUN APPLICATION
if __name__ == '__main__':

    with app.app_context():
        db.create_all()

    app.run(
        host='0.0.0.0',
        port=5001,
        debug=False
    )