"""Every op the panels list renders, and hands over its own defaults untouched.

Nothing is run, so no op environment is needed and every op is checked, GPU
ones included. What this pins is the panel's half of a run: the op runs
fine from Python, but the panel builds the arguments. microsam2 failed in
napari for exactly that reason -- its ``sigma: float | None = None`` was drawn
as a spin box, which held 0, and the op was called with sigma=0.
"""

from __future__ import annotations

import pytest

from napari_skopkit import OpsPanel, WorkflowsPanel


@pytest.fixture(params=[OpsPanel, WorkflowsPanel], ids=["ops", "workflows"])
def panel(request, make_napari_viewer, qtbot):
    widget = request.param(make_napari_viewer())
    yield widget
    widget._runner.close()


def test_every_collection_imports(panel):
    assert panel._failures == []


def test_every_op_renders_and_passes_its_defaults_through(panel):
    problems = []
    for label, spec in sorted(panel._by_label.items()):
        try:
            panel._picker.value = label
        except Exception as exc:  # noqa: BLE001 - report every op, not the first.
            problems.append(f"{label}: choosing it raised {exc!r}")
            continue

        inputs = panel._inputs
        if not inputs.runnable:
            problems.append(f"{label}: cannot be run: {inputs.blocking}")
        if inputs.invalid():
            problems.append(f"{label}: untouched inputs invalid: {inputs.invalid()}")

        problems += _changed_defaults(label, spec, inputs.values(), inputs.params)
        # A workflow stage draws its sub-op's inputs; those must come through
        # too, except where the workflow sets its own default on purpose.
        for stage in inputs.extra:
            problems += _changed_defaults(
                f"{label} / {stage.spec.function}",
                stage.spec,
                stage.values(),
                stage._inputs.params,
                overridden=stage._defaults,
            )

    assert not problems, "\n".join(problems)


def _changed_defaults(label, spec, args, drawn, overridden=()):
    """Where the panel would call the op with other than its own default."""
    found = []
    for param in spec.inputs:
        # Layers have no default; a workflow's stage plumbing is not drawn.
        if param.required or param.name not in drawn or param.name in overridden:
            continue
        if not _same(args[param.name], param.default):
            found.append(
                f"{label}: {param.name} defaults to {param.default!r} "
                f"but the panel passes {args[param.name]!r}"
            )
    return found


def _same(value, default) -> bool:
    if isinstance(default, float) and isinstance(value, (int, float)):
        return abs(value - default) <= 1e-9 * max(1.0, abs(default))
    return value == default
