import sqlite3
conn = sqlite3.connect('C:/Users/rajpu/Desktop/permaweld_ai/permaweld.db')
tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
print('Tables:', tables)
for t in tables:
    count = conn.execute(f'SELECT COUNT(*) FROM {t[0]}').fetchone()[0]
    print(f'{t[0]}: {count} rows')
conn.close()