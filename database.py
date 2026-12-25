import os
import sqlite3

# DATABASE PATH
DATABASE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "waste_collection.db"
)


# DATABASE CONNECTION
def get_db_connection():

    connection = sqlite3.connect(DATABASE_PATH)

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


# CREATE DATABASE TABLES
def create_tables():

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        # 1. USERS TABLE
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('admin', 'citizen', 'worker')),
                status TEXT NOT NULL DEFAULT 'Active'
                    CHECK(status IN ('Active', 'Inactive')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. WORKERS TABLE
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS workers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                assigned_area TEXT,
                availability TEXT DEFAULT 'Available',

                FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        # 3. COMPLAINTS TABLE
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                latitude REAL,
                longitude REAL,
                photo TEXT,

                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK(status IN (
                        'Pending',
                        'Assigned',
                        'In Progress',
                        'Resolved'
                    )),

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(citizen_id)
                    REFERENCES users(id)
            )
        """)

        # 4. ASSIGNMENTS TABLE
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                worker_id INTEGER NOT NULL,
                assigned_by INTEGER NOT NULL,
                assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,

                status TEXT NOT NULL DEFAULT 'Assigned'
                    CHECK(status IN (
                        'Assigned',
                        'In Progress',
                        'Completed'
                    )),

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id),

                FOREIGN KEY(worker_id)
                    REFERENCES workers(id),

                FOREIGN KEY(assigned_by)
                    REFERENCES users(id)
            )
            
        """)

        # 5. NOTIFICATIONS TABLE
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                complaint_id INTEGER,
                message TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(user_id)
                    REFERENCES users(id),

                FOREIGN KEY(complaint_id)
                    REFERENCES complaints(id)
            )
        """)

        connection.commit()

        print("All database tables created successfully!")

    except Exception as error:

        connection.rollback()

        print("Database Error:", error)

        raise

    finally:

        connection.close()



def create_reward_table():
    conn = get_db_connection()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reward_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_id INTEGER NOT NULL,
                complaint_id INTEGER NOT NULL UNIQUE,
                points INTEGER NOT NULL DEFAULT 10,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (citizen_id) REFERENCES users(id),
                FOREIGN KEY (complaint_id) REFERENCES complaints(id)
            )
        """)

        conn.commit()

    finally:
        conn.close()


# RUN DATABASE FILE DIRECTLY
if __name__ == "__main__":

    create_tables()