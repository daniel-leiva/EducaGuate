import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

dsn = oracledb.makedsn(
    os.getenv("DB_HOST", "127.0.0.1"),
    int(os.getenv("DB_PORT", "1521")),
    service_name=os.getenv("DB_SERVICE", "FREEPDB1")
)

with oracledb.connect(
    user=os.environ["DB_USER"],
    password=os.environ["DB_PASSWORD"],
    dsn=dsn
) as conexion:
    with conexion.cursor() as cursor:
        cursor.execute("""
            SELECT
                USER,
                SYS_CONTEXT('USERENV', 'CON_NAME'),
                COUNT(*)
            FROM USER_TABLES
            GROUP BY
                USER,
                SYS_CONTEXT('USERENV', 'CON_NAME')
        """)

        usuario, base, tablas = cursor.fetchone()

        print(f"Usuario: {usuario}")
        print(f"Base de datos: {base}")
        print(f"Tablas encontradas: {tablas}")
        print("Conexion Python-Oracle exitosa")
