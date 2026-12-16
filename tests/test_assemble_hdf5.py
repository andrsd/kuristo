import h5py
import numpy as np
import pytest
import yaml

from kuristo.actions.assemble_hdf5 import HDF5AssembleAction
from kuristo.context import Context
from kuristo.exceptions import UserException
from kuristo.job import create_jobs
from kuristo.workflow import Workflow


def create_micro_h5(path, datasets: dict):
    with h5py.File(path, "w") as f:
        for ds_name, val in datasets.items():
            clean = ds_name if ds_name.startswith("/") else f"/{ds_name}"
            f.create_dataset(clean, data=val)


def test_assemble_hdf5_scalars(tmp_path):
    f1 = tmp_path / "res_1.h5"
    f2 = tmp_path / "res_2.h5"
    f4 = tmp_path / "res_4.h5"

    create_micro_h5(f1, {"/timers/solve_time": 10.0, "/memory": 256})
    create_micro_h5(f2, {"/timers/solve_time": 5.0, "/memory": 270})
    create_micro_h5(f4, {"/timers/solve_time": 2.5, "/memory": 310})

    out_file = tmp_path / "assembled.h5"
    combinations = [{"np": 1}, {"np": 2}, {"np": 4}]

    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "scaling-job",
            "input": "res_${{ matrix.np }}.h5",
            "datasets": ["/timers/solve_time", "/memory"],
            "output": str(out_file),
            "matrix_combinations": combinations,
        },
    )

    ret = action.run()
    assert ret == 0
    assert out_file.exists()

    with h5py.File(out_file, "r") as f:
        # Check coordinate dataset
        assert "/np" in f
        assert np.array_equal(f["/np"][:], np.array([1, 2, 4]))
        assert bool(f["/np"].attrs["is_coordinate"]) is True

        # Check metric datasets
        assert "/timers/solve_time" in f
        assert np.allclose(f["/timers/solve_time"][:], [10.0, 5.0, 2.5])
        assert f["/timers/solve_time"].attrs["source_job"] == "scaling-job"
        assert list(f["/timers/solve_time"].attrs["coordinates"]) == ["np"]

        assert "/memory" in f
        assert np.array_equal(f["/memory"][:], [256, 270, 310])


def test_assemble_hdf5_arrays(tmp_path):
    f1 = tmp_path / "res_1.h5"
    f2 = tmp_path / "res_2.h5"

    create_micro_h5(f1, {"residuals": np.array([1.0, 0.1, 0.01])})
    create_micro_h5(f2, {"residuals": np.array([2.0, 0.2, 0.02])})

    out_file = tmp_path / "assembled.h5"
    combinations = [{"np": 1}, {"np": 2}]

    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "scaling-job",
            "input": "res_${{ matrix.np }}.h5",
            "datasets": ["residuals"],
            "output": str(out_file),
            "matrix_combinations": combinations,
        },
    )

    ret = action.run()
    assert ret == 0

    with h5py.File(out_file, "r") as f:
        assert "/residuals" in f
        data = f["/residuals"][:]
        assert data.shape == (2, 3)
        assert np.allclose(data[0], [1.0, 0.1, 0.01])
        assert np.allclose(data[1], [2.0, 0.2, 0.02])


def test_assemble_hdf5_multiple_matrix_variables(tmp_path):
    combinations = [
        {"np": 1, "solver": "cg"},
        {"np": 1, "solver": "gmres"},
        {"np": 2, "solver": "cg"},
        {"np": 2, "solver": "gmres"},
    ]

    for c in combinations:
        fname = tmp_path / f"res_{c['np']}_{c['solver']}.h5"
        val = 1.0 if c["solver"] == "cg" else 2.0
        create_micro_h5(fname, {"val": val * c["np"]})

    out_file = tmp_path / "assembled.h5"
    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "matrix-job",
            "input": "res_${{ matrix.np }}_${{ matrix.solver }}.h5",
            "datasets": ["val"],
            "output": str(out_file),
            "matrix_combinations": combinations,
        },
    )

    assert action.run() == 0

    with h5py.File(out_file, "r") as f:
        assert np.array_equal(f["/np"][:], [1, 1, 2, 2])
        solvers = [s.decode() if isinstance(s, bytes) else s for s in f["/solver"][:]]
        assert solvers == ["cg", "gmres", "cg", "gmres"]
        assert np.allclose(f["/val"][:], [1.0, 2.0, 2.0, 4.0])


def test_assemble_hdf5_missing_file_fails_by_default(tmp_path):
    f1 = tmp_path / "res_1.h5"
    create_micro_h5(f1, {"val": 1.0})
    # res_2.h5 is deliberately missing

    out_file = tmp_path / "assembled.h5"
    combinations = [{"np": 1}, {"np": 2}]

    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "scaling-job",
            "input": "res_${{ matrix.np }}.h5",
            "datasets": ["val"],
            "output": str(out_file),
            "matrix_combinations": combinations,
            "allow-missing": False,
        },
    )

    ret = action.run()
    assert ret == -1
    assert "Missing input file 'res_2.h5'" in action.output
    assert not out_file.exists()


def test_assemble_hdf5_missing_file_allow_missing(tmp_path):
    f1 = tmp_path / "res_1.h5"
    f3 = tmp_path / "res_3.h5"
    create_micro_h5(f1, {"val": 10.0})
    # res_2.h5 is missing
    create_micro_h5(f3, {"val": 30.0})

    out_file = tmp_path / "assembled.h5"
    combinations = [{"np": 1}, {"np": 2}, {"np": 3}]

    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "scaling-job",
            "input": "res_${{ matrix.np }}.h5",
            "datasets": ["val"],
            "output": str(out_file),
            "matrix_combinations": combinations,
            "allow-missing": True,
        },
    )

    ret = action.run()
    assert ret == 0
    assert "Warnings:" in action.output
    assert "Missing input file 'res_2.h5'" in action.output

    with h5py.File(out_file, "r") as f:
        vals = f["/val"][:]
        assert vals[0] == 10.0
        assert np.isnan(vals[1])
        assert vals[2] == 30.0


def test_assemble_hdf5_missing_dataset_fails(tmp_path):
    f1 = tmp_path / "res_1.h5"
    f2 = tmp_path / "res_2.h5"
    create_micro_h5(f1, {"val": 10.0})
    create_micro_h5(f2, {"other": 20.0})  # 'val' is missing in f2

    out_file = tmp_path / "assembled.h5"
    combinations = [{"np": 1}, {"np": 2}]

    ctx = Context(working_directory=str(tmp_path))
    action = HDF5AssembleAction(
        name="assemble",
        context=ctx,
        **{
            "from": "scaling-job",
            "input": "res_${{ matrix.np }}.h5",
            "datasets": ["val"],
            "output": str(out_file),
            "matrix_combinations": combinations,
            "allow-missing": False,
        },
    )

    assert action.run() == -1
    assert "Dataset '/val' not found in 'res_2.h5'" in action.output


def test_assemble_hdf5_validation_errors():
    ctx = Context()
    with pytest.raises(UserException) as exc:
        HDF5AssembleAction("a", ctx, output="out.h5", datasets=["d"])
    assert "'input' parameter is required" in str(exc.value)

    with pytest.raises(UserException) as exc:
        HDF5AssembleAction("a", ctx, input="in.h5", datasets=["d"])
    assert "'output' parameter is required" in str(exc.value)

    with pytest.raises(UserException) as exc:
        HDF5AssembleAction("a", ctx, input="in.h5", output="out.h5")
    assert "'datasets' parameter is required" in str(exc.value)

    with pytest.raises(UserException) as exc:
        HDF5AssembleAction("a", ctx, input="in.h5", output="out.h5", datasets=[])
    assert "'datasets' must be a non-empty list" in str(exc.value)


def test_assemble_hdf5_end_to_end_workflow(tmp_path):
    yaml_content = """
jobs:
  scaling:
    strategy:
      matrix:
        np: [1, 2, 4]
    steps:
      - name: run-step
        run: echo "simulating np=${{ matrix.np }}"

  collector:
    needs: scaling
    steps:
      - name: assemble-step
        uses: assemble/hdf5
        with:
          input: res_${{ matrix.np }}.h5
          datasets:
            - /walltime
          output: final_scaling.h5
"""
    # Create the files that the matrix jobs would have generated
    for np_val in [1, 2, 4]:
        create_micro_h5(
            tmp_path / f"res_{np_val}.h5",
            {"/walltime": float(100.0 / np_val)},
        )

    data = yaml.safe_load(yaml_content)
    wf_path = tmp_path / "ktests.yaml"
    wf_path.write_text(yaml_content)

    wf = Workflow.from_dict(str(wf_path), data)

    # Check collector job spec
    collector_spec = wf.jobs["collector"]
    assert collector_spec.needs == ["scaling"]

    collector_jobs = create_jobs(collector_spec, tmp_path)
    assert len(collector_jobs) == 1
    collector_job = collector_jobs[0]

    # Verify assemble step action preserved raw input template
    step_action = collector_job._steps[0]
    assert isinstance(step_action, HDF5AssembleAction)
    assert step_action._input_template == "res_${{ matrix.np }}.h5"

    # Execute collector step action
    ret = step_action.run()
    assert ret == 0

    final_h5 = tmp_path / "final_scaling.h5"
    assert final_h5.exists()

    with h5py.File(final_h5, "r") as f:
        assert np.array_equal(f["/np"][:], [1, 2, 4])
        assert np.allclose(f["/walltime"][:], [100.0, 50.0, 25.0])
        assert f["/walltime"].attrs["source_job"] == "scaling"


def test_assemble_hdf5_auto_from_multiple_needs_with_one_matrix(tmp_path):
    yaml_content = """
jobs:
  setup:
    steps:
      - run: echo "setup"

  scaling:
    strategy:
      matrix:
        np: [1, 2]
    steps:
      - run: echo "run"

  collector:
    needs: [setup, scaling]
    steps:
      - uses: assemble/hdf5
        with:
          input: res_${{ matrix.np }}.h5
          datasets:
            - /val
          output: assembled.h5
"""
    for np_val in [1, 2]:
        create_micro_h5(tmp_path / f"res_{np_val}.h5", {"/val": float(np_val)})

    wf_path = tmp_path / "ktests.yaml"
    wf_path.write_text(yaml_content)
    wf = Workflow.from_dict(str(wf_path), yaml.safe_load(yaml_content))

    collector_jobs = create_jobs(wf.jobs["collector"], tmp_path)
    action = collector_jobs[0]._steps[0]
    assert action.run() == 0

    with h5py.File(tmp_path / "assembled.h5", "r") as f:
        assert np.allclose(f["/val"][:], [1.0, 2.0])


def test_assemble_hdf5_explicit_from_with_multiple_matrix_jobs(tmp_path):
    yaml_content = """
jobs:
  study1:
    strategy:
      matrix:
        n: [10, 20]
    steps:
      - run: echo "study1"

  study2:
    strategy:
      matrix:
        np: [2, 4]
    steps:
      - run: echo "study2"

  collector:
    needs: [study1, study2]
    steps:
      - uses: assemble/hdf5
        with:
          from: study2
          input: res_${{ matrix.np }}.h5
          datasets:
            - /val
          output: assembled.h5
"""
    for np_val in [2, 4]:
        create_micro_h5(tmp_path / f"res_{np_val}.h5", {"/val": float(np_val * 10)})

    wf_path = tmp_path / "ktests.yaml"
    wf_path.write_text(yaml_content)
    wf = Workflow.from_dict(str(wf_path), yaml.safe_load(yaml_content))

    collector_jobs = create_jobs(wf.jobs["collector"], tmp_path)
    action = collector_jobs[0]._steps[0]
    assert action.run() == 0

    with h5py.File(tmp_path / "assembled.h5", "r") as f:
        assert np.array_equal(f["/np"][:], [2, 4])
        assert np.allclose(f["/val"][:], [20.0, 40.0])


def test_assemble_hdf5_source_job_no_matrix(tmp_path):
    yaml_content = """
jobs:
  plain:
    steps:
      - run: echo "plain"

  collector:
    needs: plain
    steps:
      - uses: assemble/hdf5
        with:
          input: res.h5
          datasets: [/val]
          output: out.h5
"""
    wf_path = tmp_path / "ktests.yaml"
    wf_path.write_text(yaml_content)
    wf = Workflow.from_dict(str(wf_path), yaml.safe_load(yaml_content))

    collector_jobs = create_jobs(wf.jobs["collector"], tmp_path)
    action = collector_jobs[0]._steps[0]
    assert action.run() == -1
    assert "does not define a strategy matrix" in action.output


def test_assemble_hdf5_source_job_not_found(tmp_path):
    yaml_content = """
jobs:
  collector:
    steps:
      - uses: assemble/hdf5
        with:
          from: nonexistent
          input: res.h5
          datasets: [/val]
          output: out.h5
"""
    wf_path = tmp_path / "ktests.yaml"
    wf_path.write_text(yaml_content)
    wf = Workflow.from_dict(str(wf_path), yaml.safe_load(yaml_content))

    collector_jobs = create_jobs(wf.jobs["collector"], tmp_path)
    action = collector_jobs[0]._steps[0]
    assert action.run() == -1
    assert "Source job 'nonexistent' not found in workflow" in action.output
