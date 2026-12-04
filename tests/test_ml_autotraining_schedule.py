"""Truth table for the actual model-selection expressions, without training."""

from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/ml-model-autotraining.yml"


@pytest.mark.parametrize("needs_training", ["true", "false"])
@pytest.mark.parametrize("model,step_name", [
    ("consensus", "Train ML Consensus Model"),
    ("quality", "Train Signal Quality Models"),
])
@pytest.mark.parametrize("event,selection,eligible", [
    ("schedule", "", {"consensus", "quality"}),
    ("workflow_dispatch", "all", {"consensus", "quality"}),
    ("workflow_dispatch", "consensus", {"consensus"}),
    ("workflow_dispatch", "quality", {"quality"}),
    ("workflow_dispatch", "risk", set()),
])
def test_training_selection_truth_table(
    needs_training, model, step_name, event, selection, eligible,
):
    workflow = yaml.safe_load(WORKFLOW.read_text())
    steps = workflow["jobs"]["check-and-train"]["steps"]
    condition = next(s["if"] for s in steps if s["name"] == step_name)
    namespace = SimpleNamespace
    context = {
        "steps": namespace(check=namespace(outputs=namespace(needs_training=needs_training))),
        "github": namespace(
            event_name=event, event=namespace(inputs=namespace(model_type=selection)),
        ),
    }
    expression = condition.replace("&&", " and ").replace("||", " or ")
    actual = eval(expression, {"__builtins__": {}}, context)
    assert actual == (needs_training == "true" and model in eligible), (
        event, selection, needs_training, model, condition
    )
