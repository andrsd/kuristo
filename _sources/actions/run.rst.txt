run (Shell Commands)
====================

The ``run`` action is the default execution action in Kuristo. Whenever a job step
defines ``run:`` without specifying ``uses:``, Kuristo executes the commands using
a local shell (by default ``sh``).


Example Usage - Single Command
------------------------------

Execute a simple command or script:

.. code-block:: yaml

   steps:
     - name: Build project
       run: make -j4


Example Usage - Multi-line Script
---------------------------------

Use the YAML block scalar ``|`` to execute a sequence of commands:

.. code-block:: yaml

   steps:
     - name: Mesh generation and simulation
       run: |
         ./generate_mesh.py --resolution fine --output mesh.exo
         ./simulate --mesh mesh.exo --output results.h5


Example Usage - Capturing Output
--------------------------------

Assign an ``id`` to a step to make its standard output available to later steps:

.. code-block:: yaml

   steps:
     - name: Run benchmark
       id: bench
       run: ./run_benchmark --json

     - name: Check result
       uses: checks/regex
       with:
         input: ${{ steps.bench.output }}
         pattern: "BENCHMARK_PASSED"


Arguments & Step Options
------------------------

``run`` (string, required)
   The shell command(s) or script to execute.

``shell`` (string, optional, default: ``"sh"``)
   Shell executable to execute the commands with (e.g. ``sh``, ``bash``, ``zsh``).

``num-cores`` (integer, optional, default: ``1``)
   Number of CPU cores required for this step. Kuristo allocates these cores from the
   available pool during execution.

``working-directory`` (string, optional)
   Directory in which to execute the command. If omitted, the job's working directory is used.

``env`` (dictionary, optional)
   Step-specific environment variables passed to the subshell. Merged with job-level environment variables.

``timeout-minutes`` (integer, optional, default: ``60``)
   Maximum time allowed for the command to run, in minutes. If exceeded, the process is terminated
   with return code 124.

``continue-on-error`` (boolean, optional, default: ``false``)
   If ``true``, a failure in this step does not cause the job to fail immediately.

``id`` (string, optional)
   Identifier for the step, allowing downstream steps to reference its standard output
   via ``${{ steps.<id>.output }}``.


.. seealso::

   - :doc:`mpi-run`
   - :doc:`../writing_workflows`
