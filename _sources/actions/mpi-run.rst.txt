core/mpi-run
=============

The ``core/mpi-run`` action executes parallel commands using an MPI process launcher.
It automatically communicates the required number of processes to Kuristo's resource
scheduler and constructs the launcher command (e.g. ``mpirun -np <N> <command>``).


Example Usage - Basic MPI Command
---------------------------------

Run an MPI simulation binary with 4 ranks:

.. code-block:: yaml

   steps:
     - name: Run parallel simulation
       uses: core/mpi-run
       with:
         num-procs: 4
         run: ./simulate --input mesh.exo --output results.h5


Example Usage - Parameterized Scaling Study
-------------------------------------------

Combine ``core/mpi-run`` with a strategy matrix to run strong or weak scaling studies:

.. code-block:: yaml

   jobs:
     scaling:
       name: Strong scaling study
       strategy:
         matrix:
           np: [1, 2, 4, 8]
       steps:
         - name: run
           uses: core/mpi-run
           with:
             num-procs: ${{ matrix.np }}
             run: ./simulate --scale --output results_${{ matrix.np }}.h5


Arguments
---------

``run`` (string, required)
   The command or executable with arguments to execute under MPI. Can be provided under ``with:``
   or directly on the step via ``run:``.

``num-procs`` (integer, optional, default: ``1``)
   Number of MPI processes (ranks) to launch. Kuristo uses this value to allocate CPU cores
   from the system resource pool. Accepts integers or matrix expressions like ``${{ matrix.np }}``.
   Also accepts the alias ``num-cores``.


MPI Launcher Configuration
--------------------------

By default, ``core/mpi-run`` uses ``mpirun`` as the MPI launcher. You can customize the launcher
executable (e.g., to ``srun`` or ``mpiexec``) in your configuration file or via environment variable:

- **In configuration file** (``.kuristo/config.yaml``):

  .. code-block:: yaml

     runner:
       mpi-launcher: srun

- **Via environment variable**:

  .. code-block:: bash

     export KURISTO_MPI_LAUNCHER=srun


.. admonition:: Notes

   - Kuristo's scheduler ensures that concurrent jobs never exceed the total available core limit.
     Setting ``num-procs: 8`` guarantees that 8 cores are reserved while the step is running.
   - Standard step options like ``working-directory``, ``env``, ``timeout-minutes``, and
     ``continue-on-error`` are fully supported with ``core/mpi-run``.


.. seealso::

   - :doc:`run`
   - :doc:`assemble-hdf5`
