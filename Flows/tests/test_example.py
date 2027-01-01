from flows.pipelines.example import transform


def test_transform_doubles_rows():
    assert transform.fn([1, 2, 3]) == [2, 4, 6]
