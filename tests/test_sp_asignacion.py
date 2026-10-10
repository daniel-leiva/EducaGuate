import oracledb
import os
import sys
import threading
import time

def get_connection():
    db_host = os.environ.get('TEST_DB_HOST', '127.0.0.1')
    db_port = os.environ.get('TEST_DB_PORT')
    db_service = os.environ.get('TEST_DB_SERVICE', 'FREEPDB1')
    db_user = os.environ.get('TEST_DB_USER', '').upper()
    db_pass = os.environ.get('TEST_DB_PASSWORD')

    if not db_port or not db_pass or db_user != 'EDUCA_TEST':
        print("ERROR DE SEGURIDAD: Faltan variables o el usuario no es EDUCA_TEST.")
        sys.exit(1)

    if int(db_port) == 1521:
        print("ERROR DE SEGURIDAD: Prohibido ejecutar pruebas en el puerto 1521 (Oficial).")
        sys.exit(1)

    dsn = f"{db_host}:{db_port}/{db_service}"
    conn = oracledb.connect(user=db_user, password=db_pass, dsn=dsn)
    conn.call_timeout = 15000 # 15 segundos max

    c = conn.cursor()
    c.execute("SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM DUAL")
    session_user = c.fetchone()[0]
    if session_user != 'EDUCA_TEST':
        print(f"ERROR DE SEGURIDAD: Sesión es {session_user}, se esperaba EDUCA_TEST.")
        conn.close()
        sys.exit(1)
        
    return conn

# Resumen individual
test_results = {}

def report(name, status, msg=""):
    test_results[name] = status
    print(f"[{status}] {name} {msg}")

def run_test_case(name, carne, seccion, anio, ciclo, expected_result, pre_setup=None, commit=False):
    conn = get_connection()
    c = conn.cursor()
    try:
        if pre_setup:
            pre_setup(c)
        
        resultado = c.var(str)
        c.callproc('sp_ProcesarAsignacionEstudiante', [carne, seccion, anio, ciclo, resultado])
        
        res_str = resultado.getvalue()
        if res_str == expected_result:
            if commit:
                conn.commit()
            report(name, "PASS", f"-> {res_str}")
        else:
            report(name, "FAIL", f"Esperado: {expected_result}, Obtenido: {res_str}")
    except Exception as e:
        report(name, "FAIL", f"Excepción: {e}")
    finally:
        if not commit:
            conn.rollback()
        conn.close()

# PRECONFIGURACIONES
def setup_p10_1(c):
    out_var = c.var(int)
    c.execute("INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) VALUES (4, '2026-02', 1000, SYSDATE - 10, 'PENDIENTE') RETURNING id_cuota INTO :1", [out_var])
    id_cuota = out_var.getvalue()[0]
    c.execute("INSERT INTO PAGO (id_cuota, monto, fecha, referencia, medio) VALUES (:1, 500, SYSDATE, 'REF-1', 'TRANSFERENCIA')", [id_cuota])

def setup_p10_2(c):
    out_var = c.var(int)
    c.execute("INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) VALUES (4, '2026-02', 1000, SYSDATE - 10, 'PENDIENTE') RETURNING id_cuota INTO :1", [out_var])
    id_cuota = out_var.getvalue()[0]
    c.execute("INSERT INTO PAGO (id_cuota, monto, fecha, referencia, medio) VALUES (:1, 1000, SYSDATE, 'REF-2', 'TRANSFERENCIA')", [id_cuota])

def setup_p10_3(c):
    out_var1 = c.var(int)
    c.execute("INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) VALUES (4, '2026-02', 1000, SYSDATE - 10, 'PENDIENTE') RETURNING id_cuota INTO :1", [out_var1])
    id_cuota1 = out_var1.getvalue()[0]
    out_var2 = c.var(int)
    c.execute("INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) VALUES (4, '2026-03', 1000, SYSDATE - 5, 'PENDIENTE') RETURNING id_cuota INTO :1", [out_var2])
    id_cuota2 = out_var2.getvalue()[0]
    c.execute("INSERT INTO PAGO (id_cuota, monto, fecha, referencia, medio) VALUES (:1, 2000, SYSDATE, 'REF-3', 'TRANSFERENCIA')", [id_cuota1])

def setup_p11_future(c):
    c.execute("SELECT id_curso_requerido FROM PRERREQUISITO WHERE id_curso_objetivo = (SELECT id_curso FROM SECCION WHERE codigo='BD2-A')")
    req = c.fetchone()[0]
    c.execute("INSERT INTO EQUIVALENCIA (id_estudiante, id_curso_reconocido, fecha, observacion) VALUES (5, :1, SYSDATE + 1, 'Eq Futura')", [req])

def setup_p11_past(c):
    c.execute("SELECT id_curso_requerido FROM PRERREQUISITO WHERE id_curso_objetivo = (SELECT id_curso FROM SECCION WHERE codigo='BD2-A')")
    req = c.fetchone()[0]
    c.execute("INSERT INTO EQUIVALENCIA (id_estudiante, id_curso_reconocido, fecha, observacion) VALUES (5, :1, SYSDATE - 1, 'Eq Pasada')", [req])

# CONCURRENCIA
def concurrencia_worker(barrier, carne, seccion, anio, ciclo, results, index):
    conn = None
    try:
        conn = get_connection()
        c = conn.cursor()
        resultado = c.var(str)
        barrier.wait(timeout=10)
        c.callproc('sp_ProcesarAsignacionEstudiante', [carne, seccion, anio, ciclo, resultado])
        res = resultado.getvalue()
        results[index] = res
        if res == 'EXITO':
            conn.commit()
        else:
            conn.rollback()
    except threading.BrokenBarrierError:
        results[index] = "BARRIER_TIMEOUT"
    except Exception as e:
        results[index] = str(e)
    finally:
        if conn:
            conn.close()

def main():
    print("Iniciando suite EDUCA_TEST...")
    try:
        tmp_conn = get_connection()
        c = tmp_conn.cursor()
        
        # Capturar cupos iniciales para validación de integridad al final
        c.execute("SELECT id_seccion, cupo_disponible FROM SECCION")
        initial_cupos = dict(c.fetchall())

        c.execute("SELECT COUNT(*) FROM user_tables")
        assert c.fetchone()[0] == 26, "Error: Faltan tablas."
        
        c.execute("SELECT COUNT(*) FROM user_constraints WHERE constraint_type = 'P'")
        assert c.fetchone()[0] == 26, "Error: Faltan PKs."
        
        c.execute("SELECT COUNT(*) FROM user_constraints WHERE constraint_type = 'R'")
        assert c.fetchone()[0] == 33, "Error: Faltan FKs."
        
        c.execute("SELECT COUNT(*) FROM user_triggers WHERE status = 'ENABLED'")
        assert c.fetchone()[0] == 8, "Error: Faltan Triggers."

        c.execute("SELECT status FROM user_objects WHERE object_name = 'SP_PROCESARASIGNACIONESTUDIANTE'")
        sp_status = c.fetchone()
        assert sp_status and sp_status[0] == 'VALID', "Procedimiento no VALID"
        tmp_conn.close()
    except Exception as e:
        print(f"Error fatal: {e}")
        sys.exit(1)

    # GRUPO A: Funcionales reversibles
    run_test_case("P01_AsignacionExitosa", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'EXITO')
    run_test_case("P02_Insolvencia", 'EG2025001', 'PROG2-A', 2026, 'SEGUNDO', 'RECHAZADO: INSOLVENTE')
    run_test_case("P03_FaltaPrerrequisito", 'EG2025008', 'PROG2-A', 2026, 'SEGUNDO', 'RECHAZADO: FALTA_PRERREQUISITO')
    run_test_case("P04_Traslape", 'EG2025002', 'PROG2-A', 2026, 'SEGUNDO', 'RECHAZADO: TRASLAPE_HORARIO') 
    run_test_case("P05_CupoAgotado", 'EG2025003', 'BD1-A', 2026, 'SEGUNDO', 'RECHAZADO: SIN_CUPO')
    run_test_case("P06_Duplicidad", 'EG2025002', 'BD1-A', 2026, 'SEGUNDO', 'DUPLICADO')
    run_test_case("P07_Inexistente", 'FAKE-999', 'PROG2-A', 2026, 'SEGUNDO', 'ESTUDIANTE_INEXISTENTE')
    run_test_case("P08_PeriodoInexistente", 'EG2025004', 'PROG2-A', 2099, 'SEGUNDO', 'PERIODO_INEXISTENTE')
    run_test_case("P09_NoElegible", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'SECCION_NO_ELEGIBLE', pre_setup=lambda c: c.execute("UPDATE SECCION SET estado='CANCELADA' WHERE codigo='PY1-V'"))
    run_test_case("P12_HorariosDiferentes", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'EXITO')
    
    # P10: Variantes aisladas de Pagos
    run_test_case("P10_1_PagoParcial", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'RECHAZADO: INSOLVENTE', pre_setup=setup_p10_1)
    run_test_case("P10_2_PagoCompleto", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'EXITO', pre_setup=setup_p10_2)
    run_test_case("P10_3_PagoExcesivo", 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', 'RECHAZADO: INSOLVENTE', pre_setup=setup_p10_3)
    
    # P11: Equivalencia diferencial aislada
    run_test_case("P11_A_EqFutura", 'EG2025005', 'BD2-A', 2026, 'SEGUNDO', 'RECHAZADO: FALTA_PRERREQUISITO', pre_setup=setup_p11_future)
    run_test_case("P11_B_EqValida", 'EG2025005', 'BD2-A', 2026, 'SEGUNDO', 'EXITO', pre_setup=setup_p11_past)

    # P14: Verificación explícita de rollback
    conn = get_connection()
    c = conn.cursor()
    try:
        resultado = c.var(str)
        c.callproc('sp_ProcesarAsignacionEstudiante', ['EG2025004', 'PY1-V', 2026, 'SEGUNDO', resultado])
        if resultado.getvalue() == 'EXITO':
            c.execute("SELECT COUNT(*) FROM ASIGNACION WHERE id_estudiante = 4")
            cnt_before = c.fetchone()[0]
            conn.rollback()
            c.execute("SELECT COUNT(*) FROM ASIGNACION WHERE id_estudiante = 4")
            cnt_after = c.fetchone()[0]
            if cnt_after < cnt_before:
                report("P14_RollbackExplicito", "PASS", "Modificaciones revertidas")
            else:
                report("P14_RollbackExplicito", "FAIL", "Datos persisten tras rollback")
        else:
            report("P14_RollbackExplicito", "FAIL", "El SP no retornó EXITO")
    except Exception as e:
        report("P14_RollbackExplicito", "FAIL", str(e))
    finally:
        conn.close()

    # P15: Commit del llamador verificado con segunda conexión
    conn1 = get_connection()
    c1 = conn1.cursor()
    try:
        c1.execute("SELECT NVL(MAX(id_intento), 0) FROM INTENTO_ASIGNACION")
        max_id_antes = c1.fetchone()[0]

        res1 = c1.var(str)
        c1.callproc('sp_ProcesarAsignacionEstudiante', ['EG2025001', 'PROG2-A', 2026, 'SEGUNDO', res1])
        if res1.getvalue() == 'RECHAZADO: INSOLVENTE':
            conn1.commit()
            
            # Segunda conexión
            conn2 = get_connection()
            c2 = conn2.cursor()
            c2.execute("SELECT id_intento FROM INTENTO_ASIGNACION WHERE id_intento > :1", [max_id_antes])
            rows = c2.fetchall()
            if len(rows) == 1:
                report("P15_CommitLlamador", "PASS", "Intento confirmado y visible")
                # Limpiar con ID exacto
                id_intento = rows[0][0]
                c2.execute("DELETE FROM INTENTO_ASIGNACION WHERE id_intento = :1", [id_intento])
                conn2.commit()
            else:
                report("P15_CommitLlamador", "FAIL", f"Se encontraron {len(rows)} intentos nuevos tras commit, se esperaba 1")
            conn2.close()
        else:
            report("P15_CommitLlamador", "FAIL", "No retornó insolvencia")
    except Exception as e:
        report("P15_CommitLlamador", "FAIL", str(e))
    finally:
        conn1.close()

    # P13: Atomicidad ante error técnico en DML
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT cupo_disponible FROM SECCION WHERE codigo='PY1-V'")
        cupo_ini = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM INTENTO_ASIGNACION")
        intentos_ini = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM ASIGNACION")
        asig_ini = c.fetchone()[0]

        c.execute("""
        CREATE OR REPLACE TRIGGER trg_test_fail_p13
        BEFORE INSERT ON ASIGNACION FOR EACH ROW
        BEGIN
            RAISE_APPLICATION_ERROR(-20999, 'Error provocado para P13');
        END;
        """)

        res_p13 = c.var(str)
        try:
            c.callproc('sp_ProcesarAsignacionEstudiante', ['EG2025004', 'PY1-V', 2026, 'SEGUNDO', res_p13])
            report("P13_ErrorTecnicoDML", "FAIL", "Debió fallar con -20999")
        except oracledb.DatabaseError as e:
            if "20999" in str(e):
                c.execute("SELECT cupo_disponible FROM SECCION WHERE codigo='PY1-V'")
                cupo_post = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM INTENTO_ASIGNACION")
                intentos_post = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM ASIGNACION")
                asig_post = c.fetchone()[0]
                
                if cupo_post == cupo_ini and intentos_post == intentos_ini and asig_post == asig_ini:
                    report("P13_ErrorTecnicoDML", "PASS", "Rollback interno verificado correctamente")
                else:
                    report("P13_ErrorTecnicoDML", "FAIL", "Datos alterados a pesar del error")
            else:
                report("P13_ErrorTecnicoDML", "FAIL", f"Error distinto a 20999: {e}")
    finally:
        try:
            conn2 = get_connection()
            conn2.cursor().execute("DROP TRIGGER trg_test_fail_p13")
            conn2.close()
        except:
            pass
        conn.rollback()
        conn.close()

    # P16: Competencia por último cupo
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT NVL(MAX(id_asignacion), 0) FROM ASIGNACION")
        max_asig = c.fetchone()[0]
        c.execute("SELECT NVL(MAX(id_intento), 0) FROM INTENTO_ASIGNACION")
        max_intento = c.fetchone()[0]
        
        c.execute("SELECT cupo_disponible FROM SECCION WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')")
        original_cupo_p16 = c.fetchone()[0]
        
        # Preparar 1 solo cupo
        c.execute("UPDATE SECCION SET cupo_disponible = 1 WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')")
        conn.commit()
        
        barrier = threading.Barrier(2)
        results_p16 = [None, None]
        start_time = time.time()
        t1 = threading.Thread(target=concurrencia_worker, args=(barrier, 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', results_p16, 0))
        t2 = threading.Thread(target=concurrencia_worker, args=(barrier, 'EG2025005', 'PY1-V', 2026, 'SEGUNDO', results_p16, 1))
        t1.start(); t2.start(); t1.join(timeout=15); t2.join(timeout=15)
        if t1.is_alive() or t2.is_alive():
            report("P16_CompetenciaUltimoCupo", "FAIL", "Hilos bloqueados")
            raise Exception("Hilos bloqueados")
        
        if set(results_p16) == {'EXITO', 'RECHAZADO: SIN_CUPO'}:
            c.execute("SELECT cupo_disponible FROM SECCION WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')")
            cupo_final = c.fetchone()[0]
            if cupo_final == 0:
                report("P16_CompetenciaUltimoCupo", "PASS", f"Cupo 0. {results_p16}")
            else:
                report("P16_CompetenciaUltimoCupo", "FAIL", f"Cupo no es 0: {cupo_final}")
        else:
            report("P16_CompetenciaUltimoCupo", "FAIL", f"Resultados inesperados: {results_p16}")
    finally:
        # Limpieza P16 exacta
        c.execute("DELETE FROM ASIGNACION WHERE id_asignacion > :1 AND id_estudiante IN (4, 5)", [max_asig])
        c.execute("DELETE FROM INTENTO_ASIGNACION WHERE id_intento > :1 AND id_estudiante IN (4, 5)", [max_intento])
        
        c.execute("UPDATE SECCION SET cupo_disponible = :1 WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')", [original_cupo_p16])
        conn.commit()
        conn.close()

    # P17: Asignación Doble Simulada
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT NVL(MAX(id_asignacion), 0) FROM ASIGNACION")
        max_asig17 = c.fetchone()[0]
        c.execute("SELECT NVL(MAX(id_intento), 0) FROM INTENTO_ASIGNACION")
        max_intento17 = c.fetchone()[0]

        c.execute("SELECT cupo_disponible FROM SECCION WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')")
        original_cupo_p17 = c.fetchone()[0]

        barrier = threading.Barrier(2)
        results_p17 = [None, None]
        t3 = threading.Thread(target=concurrencia_worker, args=(barrier, 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', results_p17, 0))
        t4 = threading.Thread(target=concurrencia_worker, args=(barrier, 'EG2025004', 'PY1-V', 2026, 'SEGUNDO', results_p17, 1))
        t3.start(); t4.start(); t3.join(timeout=15); t4.join(timeout=15)
        if t3.is_alive() or t4.is_alive():
            report("P17_AsignacionDoble", "FAIL", "Hilos bloqueados")
            raise Exception("Hilos bloqueados")
        
        if set(results_p17) == {'EXITO', 'DUPLICADO'}:
            c.execute("SELECT COUNT(*) FROM ASIGNACION WHERE id_asignacion > :1", [max_asig17])
            cnt = c.fetchone()[0]
            if cnt == 1:
                report("P17_AsignacionDoble", "PASS", "Solo se insertó 1 asignación")
            else:
                report("P17_AsignacionDoble", "FAIL", f"Se insertaron {cnt} asignaciones, se esperaba 1")
        else:
            report("P17_AsignacionDoble", "FAIL", f"Resultados inesperados: {results_p17}")
    finally:
        # Limpieza exacta P17 basada en MAX(ID)
        c.execute("DELETE FROM ASIGNACION WHERE id_asignacion > :1 AND id_estudiante = 4", [max_asig17])
        c.execute("DELETE FROM INTENTO_ASIGNACION WHERE id_intento > :1 AND id_estudiante = 4", [max_intento17])
        c.execute("UPDATE SECCION SET cupo_disponible = :1 WHERE codigo = 'PY1-V' AND id_periodo = (SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio=2026 AND ciclo='SEGUNDO')", [original_cupo_p17])
        conn.commit()
        conn.close()

    print("\n--- RESUMEN FINAL ---")
    for name, status in test_results.items():
        print(f"[{status}] {name}")
        
    failures = [name for name, status in test_results.items() if status == "FAIL"]
    
    # 6. Comprobar que el script no pueda anunciar integridad completa si los cupos finales difieren de los iniciales.
    try:
        tmp_conn = get_connection()
        c = tmp_conn.cursor()
        c.execute("SELECT id_seccion, cupo_disponible FROM SECCION")
        final_cupos = dict(c.fetchall())
        for sec_id, init_val in initial_cupos.items():
            if final_cupos.get(sec_id) != init_val:
                failures.append("Fallo de integridad de cupos")
                print(f"Error de integridad: La seccion {sec_id} inicio con {init_val} pero termino con {final_cupos.get(sec_id)}")
        tmp_conn.close()
    except Exception as e:
        failures.append(f"Error comprobando cupos finales: {e}")

    if len(test_results) < 17:
        failures.append("Faltan pruebas")
        print(f"\nError: Solo se ejecutaron {len(test_results)} pruebas de 17.")
    if failures:
        print(f"\n{len(failures)} pruebas fallaron.")
        sys.exit(1)
    else:
        print("\nTodas las pruebas superadas exitosamente y la integridad post-ejecución fue verificada.")

if __name__ == "__main__":
    main()
