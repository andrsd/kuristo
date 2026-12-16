Built-in Actions
================

This section documents all built-in actions available in Kuristo.

Each action is used inside a job step to perform a specific task — such as executing commands, launching parallel processes, assembling datasets, or validating results.

.. toctree::
   :maxdepth: 1
   :hidden:

   run
   mpi-run
   assemble-hdf5
   convergence-rate
   csv-diff
   exodiff
   h5diff
   regex
   regex-float

.. rubric:: Execution Actions

- :doc:`run` — Execute shell commands and scripts in a local subshell.
- :doc:`mpi-run` — Launch parallel applications using an MPI process launcher.

.. rubric:: Data Assembly Actions

- :doc:`assemble-hdf5` — Assemble outputs across matrix job variations into a unified HDF5 dataset.

.. rubric:: Verification & Check Actions

- :doc:`convergence-rate` — Verify empirical convergence rates from numerical datasets.
- :doc:`csv-diff` — Compare tabular CSV outputs within numerical tolerances.
- :doc:`exodiff` — Compare Exodus mesh and simulation result files.
- :doc:`h5diff` — Compare datasets in HDF5 files with relative and absolute tolerances.
- :doc:`regex` — Validate standard output or text against a regular expression.
- :doc:`regex-float` — Extract and compare floating-point values from text using regex within tolerance.
