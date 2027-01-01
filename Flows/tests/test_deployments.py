from importlib import import_module
from pathlib import Path

import pytest
import yaml
from prefect import Flow

DEPLOYMENTS = yaml.safe_load((Path(__file__).parents[1] / "prefect.yaml").read_text("utf-8"))[
    "deployments"
]


@pytest.mark.parametrize("deployment", DEPLOYMENTS, ids=lambda item: item["entrypoint"])
def test_deployment_points_to_a_flow_that_takes_its_parameters(deployment):
    module, name = deployment["entrypoint"].rsplit(".", 1)
    flow = getattr(import_module(module), name)
    assert isinstance(flow, Flow)
    assert set(deployment.get("parameters", {})) <= set(flow.parameters.properties)


def test_no_deployment_spends_money_or_overlaps_by_default():
    assert not any(item.get("parameters", {}).get("submit") for item in DEPLOYMENTS)
    assert all(item["concurrency_limit"] == 1 for item in DEPLOYMENTS)
