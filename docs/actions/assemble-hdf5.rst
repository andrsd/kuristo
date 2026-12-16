assemble/hdf5
=============

The ``assemble/hdf5`` action collects dataset outputs across all job variations of a
strategy matrix and stacks them into a single, unified HDF5 file. It also writes the
matrix variables as coordinate datasets at the root of the output file.


Example Usage
-------------

In this example, each matrix job runs a simulation with different MPI process counts
and writes individual results files (e.g. ``results_1.h5``, ``results_2.h5``). The
collector job then assembles the outputs:

.. code-block:: yaml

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
             run: ./simulate --output results_${{ matrix.np }}.h5

     assemble:
       name: Assemble results
       needs: strong-scaling
       steps:
         - name: collect
           uses: assemble/hdf5
           with:
             input: results_${{ matrix.np }}.h5
             datasets:
               - /timers/solve_time
               - /convergence/residuals
             output: scaling_study.h5


Output HDF5 Structure
---------------------

The generated output file (``scaling_study.h5``) contains:

- **Coordinate Datasets**:
  Each matrix variable is saved at the root matching its variable name (e.g. ``/np`` with values ``[1, 2, 4, 8]``).
- **Assembled Datasets**:
  Each specified dataset is stacked along axis 0 in the order of the matrix combinations:
  - If a dataset is a **scalar** in each file, it becomes a **1D array** of shape ``(N,)``.
  - If a dataset is an **array/vector** of shape ``(M,)`` in each file, it is stacked into a **2D array** of shape ``(N, M)``.
  - Metadata attributes ``source_job`` and ``coordinates`` are attached to each dataset.


Arguments
---------

``input`` (string, required)
   Path template for the per-variant HDF5 files containing matrix expressions (e.g. ``results_${{ matrix.np }}.h5``).

``datasets`` (list of strings or string, required)
   Path(s) of the dataset(s) within the input HDF5 files to extract and assemble (e.g. ``/timers/solve_time``).

``output`` (string, required)
   Path to the assembled output HDF5 file.

``from`` (string, optional)
   Name of the upstream matrix job to collect from. If omitted, Kuristo automatically infers it
   from the job's ``needs`` dependencies.

``allow-missing`` (boolean, optional, default: ``false``)
   If ``false``, any missing input file or missing dataset causes the step to fail.
   If ``true``, missing combinations are filled with ``NaN`` (for floating-point datasets) or ``0``,
   and warnings are reported in the step output.
