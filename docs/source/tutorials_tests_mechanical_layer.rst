How to test ``CrowdMechanics``
================================

From the repository root on Linux or macOS, build the shared library
and run all eight scenarios and the isolated tests.

.. code-block:: bash

   cmake -S src/mechanical_layer -B src/mechanical_layer/build -DBUILD_SHARED_LIBS=ON
   cmake --build src/mechanical_layer/build
   bash tests/mechanical_layer/run_mechanical_tests.sh

A failed assertion leaves the simulation frames available. The runner continues
through the remaining scenarios, prints a summary and returns a nonzero exit
status if any scenario failed.

To run the tests and render the results, including failed scenarios, use:

.. code-block:: bash

   bash tests/mechanical_layer/run_mechanical_tests.sh --videos

Each video run creates a folder under ``tests/mechanical_layer/movies/review.*`` with ``results.txt`` and
the available movies. The report is opened before pytest starts. Its timestamp
lets the renderer reject leftover frames from previous runs. The runner
appends the test results after rendering and leaves the reference movies
in ``movies/`` untouched.
To render existing XML frames without rerunning pytest, run
``bash tests/mechanical_layer/make_tests_videos.sh`` separately. Those frames may come from an earlier run.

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

   Check :math:`v_x(t)=1.5\exp(-2t)` in m/s and
   :math:`x(t)=1+0.75(1-\exp(-2t))` in metres for 55 input frames.

6. **Agent rotating and relaxing** (``test_t_rotation`` folder)

   Check :math:`\omega(t)=1.5\exp(-2t)` in rad/s and
   :math:`\theta(t)=0.75(1-\exp(-2t))` in radians for 40 input frames.
   Both relaxation tests include the slow tail where the engine switches
   to free motion. The CSV stores six decimal places.

7. **Near-pure rolling between agents** (``test_tangential_spring_agent_agent`` folder)

   Check that agent 2 rolls under agent 1 and that the elastic spring
   carries a load. A separate free pair tests angular momentum, including
   the orbital and spin terms, with external torques integrated by the
   trapezoidal rule.

8. **Near-pure rolling along an inclined wall** (``test_tangential_spring_agent_wall`` folder)

   Check residual slip and the elastic part of the tangential force.

Contact history and time integration
------------------------------------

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
An invalid contact file must return an error to the Python caller and
leave the input dynamics intact.

* A preloaded spring in sticking contact must advance once per Verlet step.
  With a tangential speed of 0.01 m/s and steps of 1 or 0.1 microseconds,
  the increment must agree with :math:`v_t\Delta t` to within 0.1%.
  At a wall endpoint the spring must also stay perpendicular to the normal.
* For two colliding agents, subtract each agent's own floor drag from its
  momentum change. The residual sum of contact forces along the impact
  axis must be below :math:`10^{-7}` N for equal and unequal damping rates.

How the contact tests distinguish sliding from rolling
------------------------------------------------------

The four runs use the original five-disk shapes and the material file of
each scenario. The sliding and rolling scenarios already have different
contact laws. No driver or fixture edits their material coefficients.
The black arrow labelled :math:`F_p` shows the direction of the mobile
agent's applied force. Its length is fixed within each movie. Each frame
shows the input to a 0.1 s interval. The contact measurements use the
output at the end of that interval. All four runs start with zero spin.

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
* Both runs require positive horizontal velocity at every output and
  more than 25 cm of forward travel after the first second. Horizontal
  speed must exceed absolute vertical speed on loaded frames for sliding
  and on every frame for rolling. Sliding allows less than one degree of
  rotation. Rolling requires more than 90 degrees of forward rotation
  after 1 s, with no reversal from 1.1 s onwards.
* The first recorded contact must occur after 1 s and by 3 s. From that point
  through the final output, at least 85% of frames must contain contact.
  The largest interval between contacts, including the gap from the
  last contact to the final output, must be at most 0.7 s. On each frame
  without contact after the first second, check all 25 disk pairs. The
  clearance must stay below 2 mm during the initial rebound and below
  1.5 mm after the first recorded contact. For any overlap on such a
  frame, the elastic force minus the normal damping term must be
  nonpositive. A missing compressive contact fails the test.
  Contact with agent 0 or a wall by agent 2 fails the test.

The wall reaction is an external force. Separate tests of linear and
angular momentum use a free pair in a temporary directory with a common
damping rate of 2 per second. The linear balance starts from
``AgentDynamics_free_pair_slip.xml``. The angular balance starts from
``AgentDynamics_test_tangential_spring_agent_agent.xml``. Neither changes
the initial state used for the movies.

Contact measurements
^^^^^^^^^^^^^^^^^^^^

The four sliding and rolling tests use the actual number of frames. Adjusting ``Ndt`` changes the
observed interval. Ensure the agent has space to complete that interval
before reaching another wall or agent. A run must still be long enough
to demonstrate the expected displacement or rotation.

The tests match ``AgentDynamics`` and ``AgentInteractions`` at 0.1 s intervals.
Each disk contact of the pair or ramp under study contributes one row to
``inputCSV/contact.csv``. Wall reactions on the support are checked separately.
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
  pair the ratio must pass on at least 95% of contact samples and the ratio of
  sums must also pass.
* **Rolling** requires :math:`|s|/u < 0.01` on at least 95% of contacts
  and :math:`\sum |s| / \sum u < 0.01` including the peaks. The mobile
  agent must use at least three disks. The wall test requires positive
  spin above 0.02 rad/s. The pair test uses the absolute relative spin.
  Compare the measured tangential force with the saved spring force plus
  viscous drag. The absolute tolerances are 0.02 N at the wall and 0.002 N
  for the pair. The force must stay below 95% of the Coulomb limit at
  every wall sample and on at least 95% of pair samples. The pair also
  checks the limit at every sample with a relative allowance of 0.01%.
  Require an elastic force above 0.1 N in magnitude at each wall sample
  or in root mean square for sticking pair contacts.

These checks resolve the output time scale. During unloading the sum of
the elastic and viscous normal forces can become nonpositive before the
overlap vanishes. The model then releases the contact without attraction.
