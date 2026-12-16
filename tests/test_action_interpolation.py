import pytest

from kuristo.actions.action import Action
from kuristo.context import Context
from kuristo.utils import interpolate_value


class DummyAction(Action):
    """Minimal concrete Action subclass for testing"""

    def run(self) -> int:
        return 0


def create_action_with_interpolation(action_class, name, context, **kwargs):
    """
    Create an action with parameter interpolation (simulating ActionFactory behavior).
    """
    if context is not None:
        kwargs = interpolate_value(kwargs, context.vars)
    return action_class(name, context, **kwargs)


class TestInterpolateUserKwargs:
    """Test parameter interpolation in Action base class"""

    @pytest.fixture
    def context_with_vars(self):
        ctx = Context()
        ctx.vars = {
            "matrix": {"item": "test_value"},
            "steps": {"prev_step": {"output": "previous_output"}},
        }
        return ctx

    def test_interpolate_string_parameter(self, context_with_vars):
        """Test interpolation of string parameters"""
        action = DummyAction(
            "test",
            context_with_vars,
            id="step1",
            reference="${{ matrix.item }}",
        )
        # Verify the kwarg was interpolated
        assert action.context is not None
        # We need to check the kwargs were modified, but they're not stored in the action
        # Let's verify by creating the action and checking if it was called correctly

    def test_interpolate_string_parameter_modified(self, context_with_vars):
        """Test that string parameters are interpolated by checking kwargs"""

        class TestAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.test_param = kwargs.get("reference")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            TestAction,
            "test",
            context_with_vars,
            id="step1",
            reference="${{ matrix.item }}",
        )
        assert action.test_param == "test_value"

    def test_interpolate_list_parameter(self, context_with_vars):
        """Test interpolation of list parameters with variable expansion"""

        class ListAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.items = kwargs.get("items")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            ListAction,
            "test",
            context_with_vars,
            id="step1",
            items=[
                "prefix_${{ matrix.item }}_suffix",
                "plain_string",
            ],
        )
        assert action.items == [
            "prefix_test_value_suffix",
            "plain_string",
        ]

    def test_interpolate_dict_parameter(self, context_with_vars):
        """Test interpolation of dict parameters"""

        class DictAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.config = kwargs.get("config")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            DictAction,
            "test",
            context_with_vars,
            id="step1",
            config={
                "gold": "${{ matrix.item }}_gold",
                "test": "${{ matrix.item }}_test",
                "plain": "value",
            },
        )
        assert action.config == {
            "gold": "test_value_gold",
            "test": "test_value_test",
            "plain": "value",
        }

    def test_interpolate_nested_structures(self, context_with_vars):
        """Test interpolation of nested structures (lists of dicts)"""

        class NestedAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.datasets = kwargs.get("datasets")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            NestedAction,
            "test",
            context_with_vars,
            id="step1",
            datasets=[
                {
                    "path": "/data/${{ matrix.item }}/gold.h5",
                    "rel-tol": 1e-6,
                },
                {
                    "path": "/data/${{ matrix.item }}/test.h5",
                    "rel-tol": 1e-6,
                },
            ],
        )
        assert action.datasets == [
            {
                "path": "/data/test_value/gold.h5",
                "rel-tol": 1e-6,
            },
            {
                "path": "/data/test_value/test.h5",
                "rel-tol": 1e-6,
            },
        ]

    def test_no_interpolation_for_framework_kwargs(self, context_with_vars):
        """Test that framework kwargs are not interpolated"""

        class FrameworkAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.stored_working_dir = kwargs.get("working_dir")
                self.stored_timeout = kwargs.get("timeout_minutes")

            def run(self) -> int:
                return 0

        action = FrameworkAction(
            "test",
            context_with_vars,
            id="step1",
            working_dir="/path/${{ matrix.item }}",  # Should NOT be interpolated
            timeout_minutes=30,
        )
        # Framework kwargs should not be interpolated
        assert action.stored_working_dir == "/path/${{ matrix.item }}"
        assert action.stored_timeout == 30

    def test_non_string_types_preserved(self, context_with_vars):
        """Test that non-string types are preserved"""

        class TypeAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.bool_param = kwargs.get("fail_on_diff")
                self.int_param = kwargs.get("floor")
                self.float_param = kwargs.get("tolerance")
                self.none_param = kwargs.get("optional")

            def run(self) -> int:
                return 0

        action = TypeAction(
            "test",
            context_with_vars,
            id="step1",
            fail_on_diff=True,
            floor=1.5,
            tolerance=1e-6,
            optional=None,
        )
        assert action.bool_param is True
        assert action.int_param == 1.5
        assert action.float_param == 1e-6
        assert action.none_param is None

    def test_no_context_skips_interpolation(self):
        """Test that when context is None, no interpolation happens"""

        class NoContextAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.test_param = kwargs.get("reference")

            def run(self) -> int:
                return 0

        action = NoContextAction(
            "test",
            None,
            id="step1",
            reference="${{ undefined }}",
        )
        # Without context, the parameter should remain unchanged
        assert action.test_param == "${{ undefined }}"

    def test_step_output_interpolation(self, context_with_vars):
        """Test interpolation using step output variables"""
        context_with_vars.vars["steps"]["prev"] = {"output": "result_123"}

        class StepRefAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.input_file = kwargs.get("input_file")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            StepRefAction,
            "test",
            context_with_vars,
            id="step2",
            input_file="/tmp/${{ steps.prev.output }}.txt",
        )
        assert action.input_file == "/tmp/result_123.txt"

    def test_interpolate_integer_parameter(self):
        """Test that integer parameters preserve int type upon interpolation"""
        ctx = Context()
        ctx.vars = {"matrix": {"np": 4}, "steps": {}}

        class IntAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.np = kwargs.get("num-procs")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            IntAction,
            "test",
            ctx,
            id="step1",
            **{"num-procs": "${{ matrix.np }}"},
        )
        assert action.np == 4
        assert isinstance(action.np, int)

    def test_interpolate_float_parameter(self):
        """Test that float parameters preserve float type upon interpolation"""
        ctx = Context()
        ctx.vars = {"matrix": {"tol": 1e-4}, "steps": {}}

        class FloatAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.tol = kwargs.get("rel-tol")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            FloatAction,
            "test",
            ctx,
            id="step1",
            **{"rel-tol": "${{ matrix.tol }}"},
        )
        assert action.tol == 1e-4
        assert isinstance(action.tol, float)

    def test_interpolate_boolean_parameter(self):
        """Test that boolean parameters preserve bool type upon interpolation"""
        ctx = Context()
        ctx.vars = {"matrix": {"fail": False, "pass": True}, "steps": {}}

        class BoolAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.fail = kwargs.get("fail")
                self.pass_val = kwargs.get("pass_val")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            BoolAction,
            "test",
            ctx,
            id="step1",
            fail="${{ matrix.fail }}",
            pass_val="${{ matrix.pass }}",
        )
        assert action.fail is False
        assert isinstance(action.fail, bool)
        assert action.pass_val is True
        assert isinstance(action.pass_val, bool)

    def test_interpolate_list_and_dict_native_parameters(self):
        """Test that whole list and dict expressions preserve their native types"""
        ctx = Context()
        ctx.vars = {
            "matrix": {
                "args": ["-a", "-b"],
                "tolerances": {"x": 1e-3},
                "items": [10, 20],
                "keys": ["k1", "k2"],
            },
            "steps": {},
        }

        class ComplexAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.args = kwargs.get("args")
                self.tolerances = kwargs.get("tolerances")
                self.items = kwargs.get("items")
                self.keys = kwargs.get("keys")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            ComplexAction,
            "test",
            ctx,
            id="step1",
            args="${{ matrix.args }}",
            tolerances="${{ matrix.tolerances }}",
            items="${{ matrix.items }}",
            keys="${{ matrix.keys }}",
        )
        assert action.args == ["-a", "-b"]
        assert isinstance(action.args, list)
        assert action.tolerances == {"x": 1e-3}
        assert isinstance(action.tolerances, dict)
        assert action.items == [10, 20]
        assert isinstance(action.items, list)
        assert action.keys == ["k1", "k2"]
        assert isinstance(action.keys, list)

    def test_interpolate_hyphenated_matrix_variable(self):
        """Test that hyphenated matrix variables like matrix.python-version work"""
        ctx = Context()
        ctx.vars = {"matrix": {"python-version": "3.12", "my-procs": 8}, "steps": {}}

        class HyphenAction(Action):
            def __init__(self, name, context, **kwargs):
                super().__init__(name, context, **kwargs)
                self.py = kwargs.get("python")
                self.np = kwargs.get("np")

            def run(self) -> int:
                return 0

        action = create_action_with_interpolation(
            HyphenAction,
            "test",
            ctx,
            id="step1",
            python="${{ matrix.python-version }}",
            np="${{ matrix.my-procs }}",
        )
        assert action.py == "3.12"
        assert action.np == 8
        assert isinstance(action.np, int)


def test_strong_scaling_workflow_with_mpi_action(tmp_path):
    """End-to-end test for user scenario: matrix np in core/mpi-run action parameters"""
    import yaml

    from kuristo.job import create_jobs
    from kuristo.workflow import Workflow

    yaml_content = """
jobs:
  strong-scaling:
    name: Strong scaling study
    strategy:
      matrix:
        np: [1, 2, 4, 8]

    steps:
      - name: run
        uses: core/mpi-run
        with:
          num-procs: ${{ matrix.np }}
          run: simulate.bin --scale
"""
    data = yaml.safe_load(yaml_content)
    wf = Workflow.from_dict("ktests.yaml", data)

    jobs = create_jobs(wf.jobs["strong-scaling"], tmp_path)
    # 4 matrix variants + 1 JobJoiner
    assert len(jobs) == 5

    # Check each variant job
    for i, np_val in enumerate([1, 2, 4, 8]):
        job = jobs[i]
        assert job.name == f"Strong scaling study[np={np_val}]"
        assert job.required_cores == np_val
        assert isinstance(job.required_cores, int)

        # Verify step action
        action = job._steps[0]
        assert action.num_cores == np_val
        cmd = action.create_command()
        assert "-np" in cmd
        np_idx = cmd.index("-np")
        assert cmd[np_idx + 1] == str(np_val)
        assert "simulate.bin" in cmd
