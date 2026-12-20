
from getpass import getpass

from app.core.security import hash_password
from app.db.database import SessionLocal
from app.models.models import User, ExaminerProfile


EXAMINER_EMAILS = [
    "hemadeepikaelango@gmail.com",
    "ponsubikasakthivel1627@gmail.com",
    "hema123@gmail.com",
    "subika098@gmail.com",
]


def create_examiner_accounts():
    db = SessionLocal()

    try:
        for index, email in enumerate(EXAMINER_EMAILS, start=1):
            print(f"\n--- Examiner {index}/4 ---")
            print("Email:", email)

            existing = db.query(User).filter(
                User.email == email
            ).first()

            if existing:
                if existing.role == "examiner":
                    print("Already exists as an Examiner. Skipping.")
                else:
                    print(
                        "This email already belongs to another role. "
                        "Skipping for safety."
                    )
                continue

            full_name = input("Enter Examiner Full Name: ").strip()
            username = input("Enter Examiner Username: ").strip()

            if len(full_name) < 2 or len(username) < 3:
                print("Invalid name or username. Skipping this account.")
                continue

            username_exists = db.query(User).filter(
                User.username == username
            ).first()

            if username_exists:
                print("Username already exists. Skipping this account.")
                continue

            password = getpass("Create Password: ")
            confirm_password = getpass("Confirm Password: ")

            if len(password) < 8:
                print("Password must contain at least 8 characters.")
                continue

            if password != confirm_password:
                print("Passwords do not match. Skipping this account.")
                continue

            user = User(
                email=email,
                username=username,
                full_name=full_name,
                hashed_password=hash_password(password),
                role="examiner",
                is_active=True,
            )

            db.add(user)
            db.flush()

            profile = ExaminerProfile(
                user_id=user.id,
                employee_id=f"EXM-{index:03d}",
                department="Computer Science",
                specialization="AI & Systems",
            )

            db.add(profile)
            db.commit()

            print("Examiner account created successfully.")

        print("\nExaminer account setup completed.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_examiner_accounts()
