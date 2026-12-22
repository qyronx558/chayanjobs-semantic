from psycopg.conninfo import conninfo_to_dict

from chayan_semantic.services.database import parse_prisma_url, plain_text


def test_prisma_only_options_are_dropped_and_the_schema_is_kept() -> None:
    url = "postgresql://u:p@host:5433/db?schema=site&pgbouncer=true&connection_limit=5&sslmode=require"
    conninfo, schema = parse_prisma_url(url)
    assert schema == "site"
    assert conninfo_to_dict(conninfo) == {
        "user": "u",
        "password": "p",
        "host": "host",
        "port": "5433",
        "dbname": "db",
        "sslmode": "require",
    }


def test_passwords_work_escaped_and_unescaped() -> None:
    for password in ("p@ss", "p%40ss"):
        conninfo, schema = parse_prisma_url(f"postgresql://u:{password}@localhost/db")
        assert conninfo_to_dict(conninfo)["password"] == "p@ss"
        assert schema == "public"


def test_markup_becomes_plain_text() -> None:
    assert plain_text("<p>Fee&nbsp;&amp; age</p>\n<b>limit</b>") == "Fee & age limit"
    assert plain_text(None) == ""


def test_line_breaks_escaped_tags_and_blank_text() -> None:
    assert plain_text("a<br/>b") == "a b"
    assert plain_text("&lt;b&gt; stays text") == "<b> stays text"
    assert plain_text("  \n\t ") == ""
