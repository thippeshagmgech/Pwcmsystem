from database import get_db_connection

connection = get_db_connection()

users = connection.execute("""
    SELECT id, name, email, phone, role, status
    FROM users
""").fetchall()

print("\nREGISTERED USERS")

for user in users:

    print(
        user["id"],
        user["name"],
        user["email"],
        user["phone"],
        user["role"],
        user["status"]
    )

connection.close()