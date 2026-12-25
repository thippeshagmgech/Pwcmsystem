from database import get_db_connection

try:
    connection = get_db_connection()

    print("\nDatabase Connected Successfully!")

    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()

    print("\nDatabase Tables:")

    for table in tables:
        print("-", table["name"])

    connection.close()

    print("\nDatabase Test Completed Successfully!")

except Exception as error:
    print("Database Error:", error)