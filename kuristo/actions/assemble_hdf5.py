import os
from typing import Any, Dict, List, Optional

import h5py
import numpy as np

from kuristo.actions.action import Action
from kuristo.exceptions import UserException
from kuristo.registry import action
from kuristo.utils import interpolate_str, resolve_path


@action("assemble/hdf5")
class HDF5AssembleAction(Action):
    """
    Action to collect datasets from matrix job variations and assemble them into a single HDF5 file.

    Parameters:
        from (str, optional): Name of the upstream matrix job to collect from.
            If omitted, automatically deduced from 'needs' if unambiguous.
        input (str): Path template for input HDF5 files containing matrix variable expressions,
            e.g. 'results_${{ matrix.np }}.h5'.
        datasets (list[str] or str): Dataset path(s) within the input files to extract and assemble.
        output (str): Path to the output HDF5 file.
        allow-missing (bool, optional): If False (default), missing files or datasets fail the action.
            If True, missing slices are filled with NaN or zeros.
    """

    raw_params = ["input"]

    def __init__(self, name, context, **kwargs):
        super().__init__(name, context, **kwargs)
        self._from: Optional[str] = kwargs.get("from", None)
        self._input_template: Optional[str] = kwargs.get("input", None)
        datasets = kwargs.get("datasets", None)
        self._output_file: Optional[str] = kwargs.get("output", None)
        self._allow_missing: bool = bool(kwargs.get("allow-missing", False))
        self._combinations: Optional[List[Dict[str, Any]]] = kwargs.get("matrix_combinations", None)

        if self._input_template is None:
            raise UserException("assemble/hdf5: 'input' parameter is required")
        if self._output_file is None:
            raise UserException("assemble/hdf5: 'output' parameter is required")
        if datasets is None:
            raise UserException("assemble/hdf5: 'datasets' parameter is required")

        if isinstance(datasets, str):
            datasets = [datasets]
        elif not isinstance(datasets, (list, tuple)) or len(datasets) == 0:
            raise UserException("assemble/hdf5: 'datasets' must be a non-empty list of strings")

        self._datasets: List[str] = [(ds if ds.startswith("/") else f"/{ds}") for ds in datasets]

    def _resolve_source_job_and_combinations(self):
        if self._combinations is not None:
            source_name = self._from or "matrix_job"
            return source_name, self._combinations

        if self.context is None or self.context.job_spec is None:
            raise UserException(
                "assemble/hdf5: Cannot determine matrix combinations without a job context"
            )

        job_spec = self.context.job_spec
        source_name = self._from

        if source_name is None:
            needs = job_spec.needs
            if len(needs) == 1:
                source_name = needs[0]
            elif len(needs) == 0:
                raise UserException(
                    "assemble/hdf5: 'from' was not specified and job has no 'needs' dependencies"
                )
            else:
                candidates = []
                if job_spec.workflow and job_spec.workflow.jobs:
                    for dep in needs:
                        dep_spec = job_spec.workflow.jobs.get(dep)
                        if dep_spec and dep_spec.strategy and dep_spec.strategy.matrix:
                            candidates.append(dep)
                if len(candidates) == 1:
                    source_name = candidates[0]
                elif len(candidates) == 0:
                    raise UserException(
                        f"assemble/hdf5: None of the dependencies {needs} define a strategy matrix; please specify 'from'"
                    )
                else:
                    raise UserException(
                        f"assemble/hdf5: Multiple dependencies {candidates} define strategy matrices; please specify 'from'"
                    )

        if job_spec.workflow and job_spec.workflow.jobs:
            if source_name not in job_spec.workflow.jobs:
                raise UserException(
                    f"assemble/hdf5: Source job '{source_name}' not found in workflow"
                )
            source_job = job_spec.workflow.jobs[source_name]
        else:
            raise UserException(
                f"assemble/hdf5: Cannot access workflow to find source job '{source_name}'"
            )

        if not source_job.strategy or not source_job.strategy.matrix:
            raise UserException(
                f"assemble/hdf5: Source job '{source_name}' does not define a strategy matrix"
            )

        combinations = source_job.strategy.matrix.combinations()
        if not combinations:
            raise UserException(
                f"assemble/hdf5: Strategy matrix in source job '{source_name}' produced no combinations"
            )

        return source_name, combinations

    def run(self) -> int:
        try:
            source_job_name, combinations = self._resolve_source_job_and_combinations()
        except UserException as e:
            self.output = str(e)
            return -1

        warnings = []
        n_combinations = len(combinations)
        extracted_data = {ds: {} for ds in self._datasets}

        for idx, variant in enumerate(combinations):
            file_name = interpolate_str(self._input_template, {"matrix": variant})
            file_path = resolve_path(file_name, self.working_directory)

            if not os.path.exists(file_path):
                if not self._allow_missing:
                    self.output = f"assemble/hdf5: Missing input file '{file_name}' for matrix combination {variant}"
                    return -1
                else:
                    warnings.append(f"Missing input file '{file_name}' for combination {variant}")
                    continue

            try:
                with h5py.File(file_path, "r") as h5_in:
                    for ds_path in self._datasets:
                        if ds_path not in h5_in:
                            if not self._allow_missing:
                                self.output = f"assemble/hdf5: Dataset '{ds_path}' not found in '{file_name}' for matrix combination {variant}"
                                return -1
                            else:
                                warnings.append(
                                    f"Dataset '{ds_path}' not found in '{file_name}' for combination {variant}"
                                )
                        else:
                            extracted_data[ds_path][idx] = np.asarray(h5_in[ds_path])
            except Exception as e:
                if not self._allow_missing:
                    self.output = f"assemble/hdf5: Error reading '{file_name}': {e}"
                    return -1
                else:
                    warnings.append(f"Error reading '{file_name}': {e}")

        assembled_datasets = {}
        for ds_path in self._datasets:
            slices_dict = extracted_data[ds_path]
            if not slices_dict:
                self.output = f"assemble/hdf5: No valid data found for dataset '{ds_path}' across any matrix combination"
                return -1

            sample_idx = next(iter(slices_dict.keys()))
            sample_slice = slices_dict[sample_idx]
            slice_shape = sample_slice.shape
            slice_dtype = sample_slice.dtype

            out_shape = (n_combinations, *slice_shape)
            out_array = np.empty(out_shape, dtype=slice_dtype)

            if np.issubdtype(slice_dtype, np.floating):
                fill_val = np.nan
            elif np.issubdtype(slice_dtype, np.integer):
                fill_val = 0
            elif np.issubdtype(slice_dtype, np.bool_):
                fill_val = False
            else:
                fill_val = 0

            out_array.fill(fill_val)

            for idx, data_slice in slices_dict.items():
                out_array[idx] = data_slice

            assembled_datasets[ds_path] = out_array

        output_path = resolve_path(self._output_file, self.working_directory)
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        try:
            with h5py.File(output_path, "w") as h5_out:
                matrix_keys = list(combinations[0].keys())
                for key in matrix_keys:
                    values = [comb[key] for comb in combinations]
                    if all(isinstance(v, int) for v in values):
                        coord_arr = np.array(values, dtype=np.int64)
                    elif all(isinstance(v, (int, float)) for v in values):
                        coord_arr = np.array(values, dtype=np.float64)
                    else:
                        str_dtype = h5py.string_dtype(encoding="utf-8")
                        coord_arr = np.array([str(v) for v in values], dtype=str_dtype)

                    coord_key = key if key.startswith("/") else f"/{key}"
                    if coord_key in h5_out:
                        del h5_out[coord_key]
                    coord_ds = h5_out.create_dataset(coord_key, data=coord_arr)
                    coord_ds.attrs["is_coordinate"] = True

                for ds_path, arr in assembled_datasets.items():
                    if ds_path in h5_out:
                        del h5_out[ds_path]
                    ds = h5_out.create_dataset(ds_path, data=arr)
                    ds.attrs["source_job"] = source_job_name
                    ds.attrs["coordinates"] = matrix_keys

        except Exception as e:
            self.output = f"assemble/hdf5: Failed to write output file '{output_path}': {e}"
            return -1

        summary = (
            f"assemble/hdf5: Successfully assembled {n_combinations} combinations "
            f"from '{source_job_name}' into '{output_path}'"
        )
        if warnings:
            summary += "\nWarnings:\n  " + "\n  ".join(warnings)
        self.output = summary
        return 0
