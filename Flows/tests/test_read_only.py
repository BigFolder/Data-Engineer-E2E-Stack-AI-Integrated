import pytest

from flows.classes.snowflake import check_read_only


@pytest.mark.parametrize(
    "sql",
    [
        "select 1",
        "  WITH a as (select 1) select * from a",
        "show tables",
        "-- note\n/* more */ select 1",
    ],
)
def test_reading_is_allowed(sql):
    check_read_only(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "drop table X",
        "DELETE from X",
        "insert into X select 1",
        "-- select\ndrop table X",
        "/* select */ create table X (a int)",
        "call something()",
        "",
        "-- only a comment",
    ],
)
def test_everything_else_is_refused(sql):
    with pytest.raises(ValueError, match="read-only"):
        check_read_only(sql)
