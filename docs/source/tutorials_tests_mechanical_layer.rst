How to test ``CrowdMechanics``
================================

From ``tests/mechanical_layer``, run all eight scenarios with the compiled library:

.. code-block:: bash

   ./run_mechanical_tests.sh

A failed assertion leaves the simulation frames available. The runner continues
through the remaining scenarios, prints a summary and returns a nonzero exit
status if any scenario failed.

To run the tests and render the results, including failed scenarios, use:

.. code-block:: bash

   ./run_mechanical_tests.sh --videos

Each run creates a separate ``movies/review.*`` folder with ``results.txt`` and
the available movies. The reference movies in ``movies/`` are left untouched.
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

   The first rebound at 0.9 s follows from the damped half-period of the
   frontal contact. The five-second trajectory also checks the final speed.
   A separate one-step test holds the indentation at 0.1 mm initially.
   At zero friction, tilting the body by +0.1 or -0.1 rad reverses the
   normal torque. A preloaded spring adds a known tangential torque.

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

How the contact tests distinguish sliding from rolling
------------------------------------------------------

Both agent-agent runs use the same three five-disk bodies, masses,
moments of inertia and wall. The initial state and constant loads are in
``AgentDynamics_wall_supported_pair.xml``. The driver restores these loads
after each call. All coordinates, velocities and angles are integrated.

* Agents 0 and 1 start at the upper wall with 50 N each towards the wall.
  The reaction on agent 1 must exceed 20 N. Its centre must stay within
  1 mm of (2.2, 0.849) m and its angle within 0.25 degrees of its initial
  value. Its speed must stay below 5 mm/s.
* Agent 2 starts at (2.0, 0.54) m with horizontal speed 0.04 m/s,
  zero vertical speed and zero spin. A constant 0.8 N load towards the
  wall maintains contact as the active disks change. There is no horizontal
  drive, imposed torque or withdrawal. The initial gap gives a short
  approach before a long pass under agent 1.
* The translational floor damping rate is :math:`\lambda=0.001` per second.
  The input reader requires positive damping. Before impact, check
  :math:`v_x=v_0\exp(-\lambda t)` and the integrated displacement,
  plus :math:`v_y=F_y(1-\exp(-\lambda t))/(m\lambda)`.
  The engine preserves double precision in the state XML. Rounding to
  six significant digits can exceed the indentation between disks and
  break contact on restart.
* Check the full 12 s trajectory. Horizontal velocity must stay positive
  and larger than the magnitude of vertical velocity. At each of the
  109 outputs from 1.2 to 12 s, require one contact between agents 1 and 2.
  Agent 2 must advance at least 25 cm during this interval. Its angle must
  stay within one degree of zero in sliding. In rolling it must turn by
  at least a quarter turn.

The normal damping is 40000 N s/m at both interfaces. Angular damping is
250 per second for the supports. For the moving body, the sliding test
uses 40 per second to limit the spin induced by off-centre normal forces.
The rolling test uses 0.1 per second. These experiments check two regimes.
Several parameters differ, so they cannot isolate the effect of friction
alone.

The wall exerts an external force on the pair. The momentum tests therefore
use the original free-pair inputs in an isolated temporary directory with
a common floor damping rate of 2 per second and normal damping of 13000 N s/m.
This leaves the 12 s video frames intact. The two inclined-wall tests retain their original 1 s duration.

The tests match ``AgentDynamics`` and ``AgentInteractions`` at intervals of
0.1 s. Each sample uses the disk indices reported for that instant.
The thresholds below apply at these output times. When the contact
moves to a neighbouring disk, brief double contacts, force reversals
and slip peaks can occur between frames. Resolving these events requires
measurements at the mechanical time step of 5 microseconds.
Reconstruct the common contact point
:math:`C` at half overlap, using the rotated disk offsets. With unit
normal :math:`n` towards the first agent and :math:`t = z \times n`, define

.. math::

   u = (V_i - V_j) \cdot t, \qquad
   b_k = \omega_k (C - G_k) \cdot n, \qquad
   s = u + b_i - b_j.

Require positive overlap, :math:`u>0.01` m/s and a normal force above
0.2 N for pairs or 5 N at the inclined wall. The pair threshold is a
quarter of the applied load.

* **Sliding** uses :math:`\mu=0.005` and zero tangential damping.
  Limit the rotational contribution :math:`(|b_i|+|b_j|)/u` to 5%.
  Friction must oppose slip at the Coulomb limit at every output.
* **Rolling** uses :math:`\mu=0.8` and tangential damping of 13000 N s/m.
  Limit residual slip :math:`|s|/u` to 1%. Require relative spin above
  0.02 rad/s in magnitude. For pairs, compare tangential force with the
  sum of the spring and viscous forces clipped to the Coulomb limit
  (absolute tolerance 0.002 N). At least 95% of samples must stay below
  95% of that limit. On these samples the root mean square elastic force
  must exceed 0.1 N.

A change of disk can briefly exceed the sliding or rolling ratio.
For pairs, require the bound at 95% or more of all outputs during contact
and also for the ratio of sums over all those outputs. The second check
includes every peak. For inclined walls, retain the bounds at every
output, including the 0.1 N minimum elastic force in rolling.

Each of these four scenarios writes ``inputCSV/contact.csv`` in SI units.
The columns ``translation``, ``rotation`` and ``slip`` store :math:`u`,
:math:`|b_i|+|b_j|` and :math:`s`. These outputs cannot resolve all
transients between consecutive calls.
