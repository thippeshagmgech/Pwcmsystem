from database import get_db_connection
from werkzeug.security import generate_password_hash


def create_admin():
    name = "System Administrator"
    email = "admin@gmail.com"
    phone = "9876543210"
    password = "Admin@12345"

    hashed_password = generate_password_hash(password)
    connection = get_db_connection()

    try:
        existing_admin = connection.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()

        if existing_admin:
            print("Admin account already exists!")
            return

        connection.execute(
            """
            INSERT INTO users (name, email, phone, password, role, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, email, phone, hashed_password, "admin", "Active"),
        )
        connection.commit()
        print("Admin account created successfully!")
        print("Email:", email)

    except Exception as error:
        connection.rollback()
        print("Error:", error)

    finally:
        connection.close()


if __name__ == "__main__":
    create_admin()