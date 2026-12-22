"""A private PostgreSQL for tests. The website's own database is never used."""

import os
import shutil
import socket
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql

SCHEMA_FILE = Path(__file__).parent / "fixtures" / "website_schema.sql"
WINDOWS_INSTALLS = Path("C:/Program Files/PostgreSQL")
LINUX_INSTALLS = Path("/usr/lib/postgresql")


class Website:
    """The tables of the website in a schema of their own, with rows that are public unless told otherwise."""

    def __init__(self, server_url: str) -> None:
        self._schema = f"test_{uuid4().hex}"
        self.url = f"{server_url}?schema={self._schema}"
        self._connection = psycopg.connect(server_url, autocommit=True)
        self._connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self._schema)))
        self._connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(self._schema)))
        self._connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))

    def add(self, table: str, id: str, **values: object) -> None:
        row = {"id": id, "title": id, "slug": f"{id}-slug", **values}
        statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(sql.Placeholder() * len(row)),
        )
        self._connection.execute(statement, list(row.values()))

    def drop(self) -> None:
        self._connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self._schema)))
        self._connection.close()


def programs() -> Path | None:
    """The folder of initdb and pg_ctl, or None when PostgreSQL is not installed."""
    on_path = shutil.which("initdb")
    if on_path:
        return Path(on_path).parent
    installed = [*WINDOWS_INSTALLS.glob("*/bin/initdb.exe"), *LINUX_INSTALLS.glob("*/bin/initdb")]
    return installed[-1].parent if installed else None


@contextmanager
def private_server(binaries: Path) -> Iterator[str]:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        cluster = Path(folder) / "cluster"
        port = _free_port()
        _run(binaries / "initdb", "-D", cluster, "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-sync")
        options = f"-p {port} -c listen_addresses=127.0.0.1 -c fsync=off"
        if os.name != "nt":
            options += f" -k {folder}"
        _run(binaries / "pg_ctl", "-D", cluster, "-l", Path(folder) / "log", "-o", options, "-w", "start")
        try:
            yield f"postgresql://postgres@127.0.0.1:{port}/postgres"
        finally:
            _run(binaries / "pg_ctl", "-D", cluster, "-m", "immediate", "-w", "stop")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def _run(*command: object) -> None:
    subprocess.run(
        [str(part) for part in command],
        check=True,
        timeout=60,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
