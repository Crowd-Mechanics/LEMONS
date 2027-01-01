How to test ``CrowdMechanics``
================================

From ``tests/mechanical_layer``, run the eight scenarios and the restart tests with the compiled library:

.. code-block:: bash

   ./run_mechanical_tests.sh

A failed assertion leaves the simulation frames available. The runner continues
through the remaining scenarios, prints a summary and returns a nonzero exit
status if any scenario failed.

To run the tests and render the results, including failed scenarios, use:

.. code-block:: bash

   ./run_mechanical_tests.sh --videos

Each run creates a separate ``movies/review.*`` folder with ``results.txt`` and
the available movies. The report is opened before pytest starts. Its timestamp
lets the renderer reject leftover frames from previous runs. The runner
appends the test results after rendering and leaves the reference movies
in ``movies/`` untouched.
To render existing XML frames without rerunning pytest, run
``./make_tests_videos.sh`` separately. Those frames may come from an earlier run.

.. note::

   - If ``ffmpeg`` is not already installed,
     installation instructions can be found on the official website:
     `https://ffmpeg.org/ <https://ffmpeg.org/>`__.

   - The details of the test series are described in :ref:`mechanical-tests`.
     These tests are designed to verify the behavior of each mathematical
     term in the mechanical model and are not intended as comparisons with
     experimental data. They rely on tolerance thresholds that the user can
     adjust in the respective test folders if necessary.

The eight test scenarios are as follows:

1. **Agent pushing another agent** (``test_push_agent_agent`` folder)

   Tests the force orthogonal to the contact surface, representing a damped spring interaction between two agents.
   In ``test_horizontal_momentum``, the two agents have different masses and the same
   floor damping rate :math:`\lambda`. Up to 0.3 s, the only horizontal external
   force is floor damping. The total momentum must therefore satisfy
   :math:`P_x(t) = P_x(0)\exp(-\lambda t)` across the collision.

2. **Agent colliding with a wall** (``test_push_agent_wall`` folder)

   For both contacts, the normal force is zero for non-positive overlap.
   During overlap, use :math:`F_n = \max(0, k_n h + \gamma_n \dot h)`.
   This unilateral cutoff supplements Eqs. (A.7) and (A.9) of the paper.
   The first zero of the force during unloading determines the rebound
   measured at 0.9 s. The five-second trajectory also checks the final speed.
   A separate one-step test holds the indentation at 0.1 mm initially.
   At zero friction, tilting the body by +0.1 or -0.1 rad reverses the
   normal torque. The preload experiment reads the rolling wall material
   file unchanged, so the tangential spring can carry a known load. These
   four impulse checks start from rest and use a single 1 ns step to keep
   the change in force from damping below the test tolerance.

3. **Near-pure sliding between agents** (``test_slip_agent_agent`` folder)

   Check that agent 2 slides under agent 1 while the upper wall supports
   agent 1. Check Coulomb friction at each contact sample. A separate free
   pair tests the balance of linear momentum.

4. **Near-pure sliding along an inclined wall** (``test_slip_agent_wall`` folder)

   Check the direction and magnitude of friction along the actual wall tangent.

5. **Agent translating and relaxing** (``test_t_translation`` folder)

   Compare the horizontal speed with :math:`1.5\exp(-2t)` in m/s.

6. **Agent rotating and relaxing** (``test_t_rotation`` folder)

   Compare the angular speed with :math:`1.5\exp(-2t)` in rad/s.

7. **Near-pure rolling between agents** (``test_tangential_spring_agent_agent`` folder)

   Check that agent 2 rolls under agent 1 and that the elastic spring
   carries a load. A separate free pair tests angular momentum, including
   the orbital and spin terms, with external torques integrated by the
   trapezoidal rule.

8. **Near-pure rolling along an inclined wall** (``test_tangential_spring_agent_wall`` folder)

   Check residual slip and the elastic part of the tangential force.

Contact history and substeps
----------------------------

Run the restart checks alone from the repository root after building the library.

.. code-block:: bash

   uv run python -m pytest -q tests/mechanical_layer/test_restart/test.py

These short tests run in temporary directories and produce no movie.
They compare the contact partners and local disk numbers with the geometry,
then swap two neighbours and check that restarting leaves the central
agent's velocity unchanged by the swap. They also check pure normal contacts,
mixed contacts and the spring displacement after sliding against an agent
or a wall. With zero tangential damping the saved displacement times the
negative stiffness must give the actual tangential force. If both agents
are then separated and inactive, the previous history must disappear.

Free decay gives an independent clock. At a damping rate of one per second,
a call of 0.04 s must advance exactly 8000 steps of 5 microseconds. Separate
tests check that zero intervals and a fractional step count are rejected.

How the contact tests distinguish sliding from rolling
------------------------------------------------------

The four runs use the original five-disk shapes and the material file of
each scenario. The sliding and rolling scenarios already have different
contact laws. No driver or fixture edits their material coefficients.
The white dot marks a point fixed to one shoulder. Movies use one frame
per 0.1 s of physical time. Both runs start with zero spin. All positions
and angles are integrated by the engine.

Agent against a wall
^^^^^^^^^^^^^^^^^^^^^

Both runs start on the upper edge of the enclosure. Its tangent is parallel
to (30, -7). The agent moves along it at 0.25 m/s under a constant 55 N
load towards the wall. The position includes the small elastic indentation
associated with this load. No external torque is applied.

* **Sliding** uses a 3.3 m wide enclosure. The 23.23 N tangential drive
  balances floor drag and friction, :math:`90.72 \times 0.25 + 0.01 \times 55`
  in newtons. The initial inclination offsets the normal and frictional
  torques on the supporting shoulder. The angle must vary by less than
  one degree and the agent must travel more than one metre.
* **Rolling** uses a 2.7 m wide enclosure. A constant 38 N tangential
  drive carries the body over changes of supporting disk. Check forward
  rotation at every output, at least one complete turn and at least three
  different active disks. The centre can move normal to the wall because
  the body is not circular.

The default duration is 10 s. The force, the contact law and the length of
the ramp differ between runs. They illustrate distinct regimes and cannot
isolate the effect of a single parameter.

Agent against an agent
^^^^^^^^^^^^^^^^^^^^^^

The two runs use the same initial state and loads from
``AgentDynamics_test_slip_agent_agent.xml``. Each defaults to 15 s.

* Agents 0 and 1 start against the upper wall with a 75 N load each.
  Agent 0 is the control. Its starting position at x = 2.735 m leaves
  room for the rolling agent to pass without changing partners.
  The wall reaction on agent 1 must exceed 20 N. Its centre must stay
  within 1 mm of (2.2, 0.849) m, its inclination within 0.25 degrees of
  the initial angle and its speed below 5 mm/s.
* Agent 2 starts at (2.0, 0.54) m with horizontal speed 0.044 m/s and a
  constant 0.8 N load towards the wall. It receives no horizontal drive
  or imposed torque. The floor damping rate is 0.001 per second.
  The first second of sliding checks the analytic approach including
  the XML restarts. Angular damping rates are 250 per second for the
  supports, 60 for sliding and 0.23 for rolling on the moving agent.
* Check the entire trajectory. Horizontal speed must exceed the absolute
  vertical speed and the agent must advance at least 25 cm after the
  first second. Sliding allows less than one degree of rotation. Rolling
  requires a forward turn of at least 90 degrees.
* The first recorded contact must occur after 1 s and by 3 s. From that point
  through the final output, at least 85% of frames must contain contact.
  Consecutive contact times must be at most 0.7 s apart. On each frame
  without contact after the first second, check all 25 disk pairs. The
  clearance must stay below 2 mm during the initial rebound and below
  1.5 mm after the first recorded contact. For any overlap on such a
  frame, the elastic force minus the normal damping term must be
  nonpositive. A missing compressive contact fails the test.
  Contact with agent 0 or a wall by agent 2 fails the test.

The wall reaction is an external force. Separate tests of linear and
angular momentum use a free pair in a temporary directory with a common
damping rate of 2 per second. They leave the movie frames intact.

Contact measurements
^^^^^^^^^^^^^^^^^^^^

The tests use the actual number of frames. Adjusting ``Ndt`` changes the
observed interval. Ensure the agent has space to complete that interval
before reaching another wall or agent. A run must still be long enough
to demonstrate the expected displacement or rotation.

The tests match ``AgentDynamics`` and ``AgentInteractions`` at 0.1 s intervals.
Every reported disk contact contributes one row to ``inputCSV/contact.csv``.
Frames without contact have no slip measurement. Simultaneous contacts
are retained separately and count as a single frame for contact coverage.

Reconstruct the common contact point
:math:`C` at half overlap, using the rotated disk offsets. With unit
normal :math:`n` towards the first agent and :math:`t = z \times n`, define

.. math::

   u = (V_i - V_j) \cdot t, \qquad
   b_k = \omega_k (C - G_k) \cdot n, \qquad
   s = u + b_i - b_j.

Require positive overlap and compressive force at every sampled contact.
At least 95% must exceed 0.1 N for pairs or 5 N for the ramp. The relative
translation must exceed 5 mm/s. The columns ``translation``, ``rotation`` and
``slip`` store :math:`u`, :math:`|b_i|+|b_j|` and :math:`s` in m/s.

* **Sliding** limits :math:`(|b_i|+|b_j|)/u` to 5%. Friction must oppose
  slip at the Coulomb limit. The wall test checks every contact. For a
  pair the ratio must pass at least 95% of the time and the ratio of
  sums must also pass.
* **Rolling** requires :math:`|s|/u < 0.01` on at least 95% of contacts
  and :math:`\sum |s| / \sum u < 0.01` including the peaks. Relative spin
  must exceed 0.02 rad/s in magnitude. Check the spring force against
  the saved displacement after accounting for viscous force and the
  Coulomb limit. Require an elastic force above 0.1 N at each wall
  sample or in root mean square for sticking pair contacts.

These checks resolve the output time scale. During unloading the sum of
the elastic and viscous normal forces can become nonpositive before the
overlap vanishes. The model then releases the contact without attraction.
