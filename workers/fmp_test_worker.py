"""
fmp_test_worker.py — an isolated subprocess for testing a FileMaker ODBC
connection. Deliberately a SEPARATE process, not a function called
in-process from the GUI.

Why: FileMaker's ODBC driver is known-fragile (filemaker_sync/CLAUDE.md's
GUI-status notes already document it not reliably handling concurrent
access). Confirmed live here: closing FileMaker Pro, then clicking "Test
FileMaker Connection" while the GUI called pyodbc.connect() directly in a
background thread, crashed the WHOLE app -- not a catchable Python
exception, a hard driver-level crash that took the calling process down
with it. Running the connect attempt in its own subprocess means a crash
there only kills that subprocess; the GUI survives and reports it as a
normal failure.

Prints exactly one line: "OK|<message>" or "FAIL|<message>".
"""
import sys


def main():
    if len(sys.argv) < 4:
        print("FAIL|usage: fmp_test_worker.py <dsn> <user> <pwd>")
        return
    dsn, user, pwd = sys.argv[1], sys.argv[2], sys.argv[3]

    try:
        import pyodbc
    except ImportError:
        print("FAIL|pyodbc is not installed")
        return

    try:
        cnxn = pyodbc.connect(f"DSN={dsn};UID={user};PWD={pwd}", timeout=15)
        cnxn.close()
        print(f"OK|Connected (DSN={dsn}, user={user})")
    except Exception as e:
        print(f"FAIL|{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
