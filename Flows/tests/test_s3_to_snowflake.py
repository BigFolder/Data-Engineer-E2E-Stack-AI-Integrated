from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from flows.classes.s3_to_snowflake import CsvColumn, CsvTable, S3CsvLoader
from flows.pipelines import clothing_reviews

TABLE = CsvTable(
    "REVIEWS",
    "reviews",
    (
        CsvColumn("", "ID", "number", unique=True),
        CsvColumn("Text", "TEXT", "varchar", max_empty=0.5),
    ),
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


def test_check_file_allows_a_normal_share_of_empty_values(tmp_path):
    assert make_loader()[0].check_file(write(tmp_path, ",Text\n0,a\n1,\n")) == 2


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (",Text\n0,a\n1,\n2, \n", r"TEXT is empty in 2 of 3 rows \(allowed: 50%\)"),
        (",Text\n0,a\n,b\n", r"ID is empty in 1 of 2 rows \(allowed: 0%\)"),
        (",Text\n0,a\n1,b\n0,c\n", "ID repeats an earlier value in 1 rows"),
        (",Text\n", "no data rows"),
        # Every problem is listed
        (",Text\n0,\n0,\n", "ID repeats.*; TEXT is empty"),
    ],
)
def test_check_file_rejects_bad_data(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        make_loader()[0].check_file(write(tmp_path, text))


def test_check_size_rejects_a_file_that_may_be_cut_off():
    loader = make_loader([{"ROW_COUNT": 100}])[0]
    loader.check_size(90, 2026)
    with pytest.raises(ValueError, match="89 rows, but the one in use for 2026 has 100"):
        loader.check_size(89, 2026)


def test_check_size_allows_any_first_file():
    make_loader([{"ROW_COUNT": 0}])[0].check_size(1, 2026)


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


def test_download_copies_a_file_from_the_stage_folder(tmp_path):
    s3 = MagicMock()
    path = tmp_path / "copy.csv"
    assert make_loader(STAGE, s3)[0].download("1a2b.csv", path) == "raw/reviews/1a2b.csv"
    s3.download_file.assert_called_once_with("demo-bucket", "raw/reviews/1a2b.csv", str(path))


def test_download_reports_a_missing_file(tmp_path):
    s3 = MagicMock()
    s3.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
    with pytest.raises(FileNotFoundError, match="raw/reviews/1a2b.csv"):
        make_loader(STAGE, s3)[0].download("1a2b.csv", tmp_path / "copy.csv")
    s3.download_file.assert_not_called()


@pytest.mark.parametrize("name", ["../other/x.csv", "folder/x.csv", "x.txt", ""])
def test_download_only_takes_plain_file_names(tmp_path, name):
    with pytest.raises(ValueError, match="Not the name of a CSV file"):
        make_loader(STAGE)[0].download(name, tmp_path / "copy.csv")


def statements(connection):
    return [call.args[0] for call in connection.query.call_args_list]


def make_loading_loader(copy_result, clashes=0):
    """A loader whose connection answers the copy and the search for clashing IDs."""
    loader, connection = make_loader()

    def answer(sql, params=None):
        if sql.startswith("copy"):
            return [copy_result]
        return [{"CLASHES": clashes}] if sql.startswith("with") else []

    connection.query.side_effect = answer
    return loader, connection


def test_load_replaces_the_rows_of_the_same_file_and_year():
    loader, connection = make_loading_loader({"rows_loaded": 5})

    assert loader.load("raw/reviews/x.csv", 5, 2026) == 5

    begin, delete, copy, clashes, commit = connection.query.call_args_list
    assert (begin.args[0], commit.args[0]) == ("begin", "commit")
    assert "delete from REVIEWS where _SOURCE_FILE = %s and (_FILE_YEAR = %s" in delete.args[0]
    assert delete.args[1] == ["raw/reviews/x.csv", 2026]
    assert "copy into REVIEWS (ID, TEXT, _SOURCE_FILE, _LOADED_AT, _FILE_YEAR)" in copy.args[0]
    assert "metadata$start_scan_time, 2026 from @S3_RAW/reviews/" in copy.args[0]
    # Without force, Snowflake would skip the file after its rows were deleted
    assert "force = true" in copy.args[0]
    assert copy.args[1] == ["x.csv"]
    assert "new.ID = other.ID" in clashes.args[0]


@pytest.mark.parametrize(
    ("copy_result", "clashes", "message"),
    [
        ({"rows_loaded": 4}, 0, "expected to load 5 rows"),
        ({"status": "Copy executed with 0 files processed."}, 0, "expected to load 5 rows"),
        ({"rows_loaded": 5}, 3, "3 values of ID are already in use for another year"),
    ],
)
def test_load_keeps_the_old_rows_if_something_is_wrong(copy_result, clashes, message):
    loader, connection = make_loading_loader(copy_result, clashes)
    with pytest.raises(ValueError, match=message):
        loader.load("raw/reviews/x.csv", 5, 2026)
    assert statements(connection)[-1] == "rollback"
    assert "commit" not in statements(connection)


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
