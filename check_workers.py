from database import get_db_connection

connection = get_db_connection()

print("\n========== USERS TABLE ==========")

users = connection.execute("""
    SELECT id, name, email, role, status
    FROM users
""").fetchall()

for user in users:
    print(dict(user))

print("\n========== WORKERS TABLE ==========")

workers = connection.execute("""
    SELECT *
    FROM workers
""").fetchall()

for worker in workers:
    print(dict(worker))

print("\nTotal worker accounts:",
      connection.execute("""
          SELECT COUNT(*) FROM users
          WHERE role = 'worker'
      """).fetchone()[0])

print("\nTotal worker profiles:",
      connection.execute("""
          SELECT COUNT(*) FROM workers
      """).fetchone()[0])

connection.close()