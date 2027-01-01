from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from flows.classes.s3_to_snowflake import CsvColumn, CsvTable, S3CsvLoader
from flows.pipelines import clothing_reviews

TABLE = CsvTable(
    "REVIEWS", "reviews", (CsvColumn("", "ID", "number"), CsvColumn("Text", "TEXT", "varchar"))
)
STAGE = [
    {
        "parent_property": "STAGE_LOCATION",
        "property": "URL",
        "property_value": '["s3://demo-bucket/raw/"]',
    }
]


def make_loader(query_result=None, s3=None):
    connection = MagicMock()
    connection.query.return_value = query_result or []
    return S3CsvLoader(connection, TABLE, s3_client=s3 or MagicMock()), connection


def write(tmp_path, text):
    path = tmp_path / "reviews.csv"
    path.write_text(text, encoding="utf-8", newline="")
    return path


def test_check_file_counts_records_not_lines(tmp_path):
    path = write(tmp_path, ',Text\n0,"two\r\nlines, and a ""quote"""\n1,\n')
    assert make_loader()[0].check_file(path) == 2


@pytest.mark.parametrize(
    ("text", "message"),
    [("id,Text\n0,a\n", "expected columns"), (",Text\n0,a\n1,b,c\n", "line 3"), ("", "found")],
)
def test_check_file_rejects_bad_files(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        make_loader()[0].check_file(write(tmp_path, text))


def test_upload_sends_new_files_to_the_stage_folder(tmp_path):
    s3 = MagicMock()
    s3.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
    path = write(tmp_path, ",Text\n0,a\n")

    key = make_loader(STAGE, s3)[0].upload(path)

    assert key.startswith("raw/reviews/") and key.endswith(".csv")
    s3.upload_file.assert_called_once_with(str(path), "demo-bucket", key)


def test_upload_skips_files_already_in_s3(tmp_path):
    s3 = MagicMock()
    make_loader(STAGE, s3)[0].upload(write(tmp_path, ",Text\n0,a\n"))
    s3.upload_file.assert_not_called()


def test_upload_does_not_hide_access_errors(tmp_path):
    s3 = MagicMock()
    s3.head_object.side_effect = ClientError({"Error": {"Code": "403"}}, "HeadObject")
    with pytest.raises(ClientError):
        make_loader(STAGE, s3)[0].upload(write(tmp_path, ",Text\n0,a\n"))


def test_load_adds_up_rows_and_handles_nothing_new():
    loader, connection = make_loader([{"rows_loaded": 2}, {"rows_loaded": 3}])
    assert loader.load() == 5
    sql = connection.query.call_args.args[0]
    assert "copy into REVIEWS (ID, TEXT, _SOURCE_FILE, _LOADED_AT)" in sql
    assert "from @S3_RAW/reviews/" in sql

    nothing_new = [{"status": "Copy executed with 0 files processed."}]
    assert make_loader(nothing_new)[0].load() == 0


@pytest.mark.parametrize("name", ["REVIEWS; drop table X", "reviews", ""])
def test_table_names_must_be_plain(name):
    with pytest.raises(ValueError, match="plain"):
        CsvTable(name, "reviews", TABLE.columns)


def test_row_count_mismatch_fails(monkeypatch):
    connection = MagicMock()
    connection.return_value.__enter__.return_value.query.return_value = [{"ROW_COUNT": 9}]
    monkeypatch.setattr(clothing_reviews, "SnowflakeConnection", connection)
    monkeypatch.setattr("flows.classes.s3_to_snowflake.boto3.client", MagicMock())

    clothing_reviews.check_row_count.fn("raw/x.csv", 9)
    with pytest.raises(ValueError, match="expected 10 rows in Snowflake, found 9"):
        clothing_reviews.check_row_count.fn("raw/x.csv", 10)
