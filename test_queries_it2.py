import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    dsn = oracledb.makedsn(
        os.getenv("DB_HOST", "127.0.0.1"),
        int(os.getenv("DB_PORT", "1521")),
        service_name=os.getenv("DB_SERVICE", "FREEPDB1")
    )
    return oracledb.connect(
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        dsn=dsn
    )

def check_baseline(cursor, stage="Pre-test"):
    print(f"\n--- {stage} Baseline Check ---")
    
    # 26 tables
    cursor.execute("SELECT COUNT(*) FROM USER_TABLES")
    tables = cursor.fetchone()[0]
    
    # 14 students
    cursor.execute("SELECT COUNT(*) FROM ESTUDIANTE")
    students = cursor.fetchone()[0]
    
    # 32 assignments
    cursor.execute("SELECT COUNT(*) FROM ASIGNACION")
    assignments = cursor.fetchone()[0]
    
    # 24 act details
    cursor.execute("SELECT COUNT(*) FROM DETALLE_ACTA")
    act_details = cursor.fetchone()[0]
    
    # 8 enabled triggers
    cursor.execute("SELECT COUNT(*) FROM USER_TRIGGERS WHERE STATUS = 'ENABLED'")
    triggers = cursor.fetchone()[0]
    
    print(f"Tables: {tables} (Expected: 26)")
    print(f"Students: {students} (Expected: 14)")
    print(f"Assignments: {assignments} (Expected: 32)")
    print(f"Act Details: {act_details} (Expected: 24)")
    print(f"Enabled Triggers: {triggers} (Expected: 8)")
    
    assert tables == 26, "Table count mismatch!"
    assert students == 14, "Student count mismatch!"
    assert assignments == 32, "Assignment count mismatch!"
    assert act_details == 24, "Act detail count mismatch!"
    assert triggers == 8, "Trigger count mismatch!"
    print("Baseline checks passed.\n")

def run_query_file(cursor, filepath):
    with open(filepath, 'r') as f:
        query = f.read()
    print(f"Executing: {filepath}")
    cursor.execute(query)
    columns = [col[0] for col in cursor.description]
    rows = cursor.fetchall()
    
    print(f"Row count: {len(rows)}")
    print(f"Columns: {', '.join(columns)}")
    for i, row in enumerate(rows):
        print(f" Row {i+1}: {row}")
    print("-" * 50)

if __name__ == "__main__":
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        check_baseline(cursor, "Pre-test")
        
        queries = [
            "database/queries/04_intentos_sin_prerrequisitos.sql",
            "database/queries/05_tasa_desercion_reprobacion.sql",
            "database/queries/06_traslapes_aulas.sql",
            "database/queries/07_promedio_alto_insolvencia.sql"
        ]
        
        for q in queries:
            run_query_file(cursor, q)
            
        check_baseline(cursor, "Post-test")
        
    finally:
        cursor.close()
        conn.close()
