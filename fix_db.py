import sqlite3

conn = sqlite3.connect("expenses.db")
cursor = conn.cursor()

try:
    cursor.execute("ALTER TABLE expenses ADD COLUMN user_id INTEGER")
    print("user_id column added successfully")

except sqlite3.OperationalError as e:
    print("Column already exists or error:", e)

conn.commit()
conn.close()