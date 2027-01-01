"""
Share contact measurements across the sliding and rolling tests.

Pytest discovers the ``contacts`` fixture in this file automatically.
Tests in ``test_slip_*`` and ``test_tangential_spring_*`` request it by
declaring a ``contacts`` parameter. The fixture relies on the scenario's
``df`` fixture to run the simulation and provide the trajectories.

An off-centre normal force can rotate an agent even while it slides.
To distinguish sliding from rolling, the fixture reconstructs the contact
point from the five-disk geometry and computes the relative tangential
velocity there, accounting for both translation and rotation.

The fixture matches motion and force data at each output time. A row
represents one disk contact, so a change of support can produce two rows
or a brief gap. The tests bound both the duration and size of these gaps.
Tests in the same session reuse the resulting DataFrame in SI units.
A copy is saved to ``inputCSV/contact.csv`` in the scenario directory.
"""

# Copyright  2025  Institute of Light and Matter, CNRS UMR 5306, University Claude Bernard Lyon 1
# Contributors: Oscar DUFOUR, Maxime STAPELLE, Alexandre NICOLAS

# This software is a computer program designed to generate a realistic crowd from anthropometric data and
# simulate the mechanical interactions that occur within it and with obstacles.

# This software is governed by the CeCILL-B license under French law and abiding by the rules of distribution
# of free software.  You can  use, modify and/ or redistribute the software under the terms of the CeCILL-B
# license as circulated by CEA, CNRS and INRIA at the following URL "http://www.cecill.info".

# As a counterpart to the access to the source code and  rights to copy, modify and redistribute granted by
# the license, users are provided only with a limited warranty  and the software's author,  the holder of the
# economic rights,  and the successive licensors  have only  limited liability.

# In this respect, the user's attention is drawn to the risks associated with loading,  using,  modifying
# and/or developing or reproducing the software by the user in light of its specific status of free software,
# that may mean  that it is complicated to manipulate,  and  that  also therefore means  that it is reserved
# for developers  and  experienced professionals having in-depth computer knowledge. Users are therefore
# encouraged to load and test the software's suitability as regards their requirements in conditions enabling
# the security of their systems and/or data to be ensured and,  more generally, to use and operate it in the
# same conditions as regards security.

# The fact that you are presently reading this means that you have had knowledge of the CeCILL-B license and that
# you accept its terms.

import math
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from numpy.typing import NDArray

Vector = NDArray[np.float64]


def _vector(element: ET.Element, name: str) -> Vector:
    """
    Read a two-component XML attribute.

    Parameters
    ----------
    element : ET.Element
        XML element containing the vector.
    name : str
        Attribute with comma-separated coordinates.

    Returns
    -------
    Vector
        Two components in the element coordinate system.
    """
    return np.array([float(x) for x in element.attrib[name].split(",")])


def _disk(body: ET.Element, state: ET.Element, index: int) -> tuple[Vector, float]:
    """
    Rotate the active disk offset from the body frame to the world frame.

    Parameters
    ----------
    body : ET.Element
        Static geometry of the five-disk agent.
    state : ET.Element
        Current position and orientation of the agent.
    index : int
        Index of the contacting disk in the static geometry.

    Returns
    -------
    tuple[Vector, float]
        Disk centre in world coordinates and radius, in metres.
    """
    assert 0 <= index < 5
    disk = body.findall("Shape")[index]
    angle = float(state.attrib["Theta"])
    c, s = math.cos(angle), math.sin(angle)
    center = _vector(state, "Position") + np.array([[c, -s], [s, c]]) @ _vector(disk, "Position")
    return center, float(disk.attrib["Radius"])


def _contact_geometry(bodies: list[ET.Element], states: list[ET.Element], contact: ET.Element) -> tuple[Vector, Vector, float]:
    """
    Reconstruct the normal, contact point and overlap independently of the force.

    Parameters
    ----------
    bodies : list[ET.Element]
        One agent against the wall or a pair of agents.
    states : list[ET.Element]
        Kinematics in the same order as the bodies.
    contact : ET.Element
        Interaction identifying the disk and its partner.

    Returns
    -------
    tuple[Vector, Vector, float]
        Unit normal towards the first body, contact point and overlap in metres.
    """
    # The active disks change as the moving agent passes the support.
    if len(states) == 2:
        center, radius = _disk(bodies[0], states[0], int(contact.attrib["ParentShape"]))
        other, other_radius = _disk(bodies[1], states[1], int(contact.attrib["ChildShape"]))
    else:
        # The upper edge is fixed, but contact moves from one shoulder to the other.
        assert contact.attrib["CornerId"] == "2"
        center, radius = _disk(bodies[0], states[0], int(contact.attrib["ShapeId"]))
        corners = ET.parse("static/Geometry.xml").findall("./Wall/Corner")
        start = _vector(corners[2], "Coordinates")
        edge = _vector(corners[3], "Coordinates") - start
        fraction = (center - start) @ edge / (edge @ edge)
        assert 0.0 < fraction < 1.0
        other, other_radius = start + fraction * edge, 0.0
    distance = float(np.linalg.norm(center - other))
    normal = (center - other) / distance
    overlap = radius + other_radius - distance
    point = center - (radius - overlap / 2) * normal
    return normal, point, overlap


def _unloaded_gap(bodies: list[ET.Element], states: list[ET.Element]) -> float:
    """
    Check all disk pairs for a missed compressive load on a frame without contact.

    Parameters
    ----------
    bodies : list[ET.Element]
        The two five-disk agents made of the same material.
    states : list[ET.Element]
        Positions, velocities and spins at the end of the step.

    Returns
    -------
    float
        Smallest signed clearance in metres, negative during overlap.
    """
    disks = [[_disk(body, state, j) for j in range(5)] for body, state in zip(bodies, states, strict=True)]
    gap = math.inf
    for a, ra in disks[0]:
        for b, rb in disks[1]:
            distance = float(np.linalg.norm(a - b))
            overlap = ra + rb - distance
            gap = min(gap, -overlap)
            if overlap <= 0:
                continue
            # A separating spring can unload before the disks cease to overlap.
            # Spin about the disk centre contributes no velocity along the normal.
            normal = (a - b) / distance
            speeds = []
            for center, state in zip((a, b), states, strict=True):
                x, y = center - _vector(state, "Position")
                velocity = _vector(state, "Velocity") + float(state.attrib["Omega"]) * np.array([-y, x])
                speeds.append(float(velocity @ normal))
            materials = ET.parse("static/Materials.xml")
            material = materials.find(".//Material[@Id='human_naked']")
            law = materials.find(".//Contact[@Id1='human_naked'][@Id2='human_naked']")
            assert material is not None and law is not None
            young = float(material.attrib["YoungModulus"])
            shear = float(material.attrib["ShearModulus"])
            stiffness = 2 * shear**2 / (4 * shear - young)
            load = stiffness * overlap - float(law.attrib["GammaNormal"]) * (speeds[0] - speeds[1])
            assert load <= 0, f"Missing compressive contact ({load} N)"
    return gap


def _samples(time: float, bodies: list[ET.Element], *, before_contact: bool) -> list[dict[str, float]]:
    """
    Match dynamics and forces at the end of the same simulation step.

    Parameters
    ----------
    time : float
        End time of the output interval in seconds.
    bodies : list[ET.Element]
        Static agent definitions ordered as in the interaction.
    before_contact : bool
        Whether the first loaded frame has yet to be recorded.

    Returns
    -------
    list[dict[str, float]]
        One measurement per active disk contact. An empty list denotes separation.
    """
    output = Path("outputXML")
    agents = ET.parse(output / f"AgentDynamics output t={time:.1f}.xml")
    interactions = ET.parse(output / f"AgentInteractions t={time:.1f}.xml")
    pair = len(bodies) == 2
    states = []
    for body in bodies:
        state = agents.find(f"./Agent[@Id='{body.attrib['Id']}']/Kinematics")
        assert state is not None
        states.append(state)
    if pair:
        matches = interactions.findall("./Agent[@Id='1']/Agent[@Id='2']/Interaction")
        assert len(matches) == len(interactions.findall(".//Interaction")), f"Unexpected partner at {time} s"
        if not matches and time > 1.0:
            # The initial rebound can be larger than a subsequent disk change.
            gap = _unloaded_gap(bodies, states)
            assert gap < (0.002 if before_contact else 0.0015), (time, gap)
    else:
        matches = interactions.findall("./Agent[@Id='0']/Wall")
        assert matches and all(item.attrib["WallId"] == "0" for item in matches), f"Lost ramp at {time} s"
    return [_sample(time, bodies, states, contact) for contact in matches]


def _sample(time: float, bodies: list[ET.Element], states: list[ET.Element], contact: ET.Element) -> dict[str, float]:
    """
    Resolve translation, rotation and contact forces in the local contact frame.

    Parameters
    ----------
    time : float
        End time of the output interval in seconds.
    bodies : list[ET.Element]
        Static definitions of the contacting bodies.
    states : list[ET.Element]
        Current kinematics in the same order.
    contact : ET.Element
        Disk indices, forces and spring history reported by the engine.

    Returns
    -------
    dict[str, float]
        Kinematics and force measurements for one contact in SI units.
    """
    pair = len(bodies) == 2
    first = states[0]
    normal, point, overlap = _contact_geometry(bodies, states, contact)
    tangent = np.array([-normal[1], normal[0]])
    # With t = z cross n, (omega cross GC) dot t = omega * (GC dot n).
    u = _vector(first, "Velocity") @ tangent
    omega = float(first.attrib["Omega"])
    spin_i = omega * float((point - _vector(first, "Position")) @ normal)
    spin_j = 0.0
    if pair:
        second = states[1]
        u -= _vector(second, "Velocity") @ tangent
        other_omega = float(second.attrib["Omega"])
        spin_j = other_omega * float((point - _vector(second, "Position")) @ normal)
        omega -= other_omega

    fn, ft = _vector(contact, "Fn"), _vector(contact, "Ft")
    # Check each force against the contact frame reconstructed from the disk geometry.
    assert abs(fn @ tangent) < 1e-4 * np.linalg.norm(fn)
    assert abs(ft @ normal) < 1e-4 * np.linalg.norm(ft)
    sample = {
        "t": time,
        "overlap": overlap,
        "translation": u,
        "rotation": abs(spin_i) + abs(spin_j),
        "slip": u + spin_i - spin_j,
        "relative_spin": omega,
        "normal": fn @ normal,
        "tangential": ft @ tangent,
        "extension": _vector(contact, "TangentialRelativeDisplacement") @ tangent,
    }
    if pair:
        sample["support_disk"] = int(contact.attrib["ParentShape"])
        sample["moving_disk"] = int(contact.attrib["ChildShape"])
    else:
        sample["moving_disk"] = int(contact.attrib["ShapeId"])
        sample["theta"] = float(first.attrib["Theta"])
    return sample


@pytest.fixture(scope="session")
def contacts(df: pd.DataFrame) -> pd.DataFrame:
    """
    Collect every prescribed contact sample during the loaded phase.

    Parameters
    ----------
    df : pd.DataFrame
        Input trajectories produced by the scenario fixture.

    Returns
    -------
    pd.DataFrame
        Contact velocities, force components and spring extension in SI units.
    """
    bodies = ET.parse("static/Agents.xml").findall("Agent")
    pair = len(bodies) == 3
    assert [b.attrib["Id"] for b in bodies] == (["0", "1", "2"] if pair else ["0"])
    assert all(len(body.findall("Shape")) == 5 for body in bodies)
    # Each input corresponds to one output 0.1 s later, including the last step.
    steps = len(df) // len(bodies)
    assert len(df) == steps * len(bodies) and steps > 0
    assert len(list(Path("outputXML").glob("AgentDynamics output t=*.xml"))) == steps
    assert np.isfinite(df.to_numpy()).all()
    for index in range(len(bodies)):
        np.testing.assert_allclose(df.loc[df["ID"] == index, "t"], np.arange(steps) / 10, atol=1e-8)
    moving = bodies[1:] if pair else bodies
    rows: list[dict[str, float]] = []
    for step in range(1, steps + 1):
        rows.extend(_samples(step / 10, moving, before_contact=not rows))
    assert rows, "No measured contact"
    samples = pd.DataFrame(rows).set_index("t")
    if pair:
        # Count distinct frames, so simultaneous contacts cannot compensate for a gap.
        times = samples.index.unique().to_numpy(dtype=float)
        # The first rebound can precede the first sampled contact. Include
        # detached frames at the end when measuring coverage and gap duration.
        assert 1.0 < times[0] <= 3.0
        assert len(times) >= 0.85 * (steps - round(times[0] * 10) + 1)
        assert np.diff(np.append(times, steps / 10)).max() <= 0.7 + 1e-8
    materials = ET.parse("static/Materials.xml")
    partner = "human_naked" if pair else "concrete"
    law = materials.find(f".//Contact[@Id1='{partner}'][@Id2='human_naked']")
    assert law is not None
    mu = float(law.attrib["KineticFriction"])
    assert mu > 0
    samples["limit"] = mu * samples["normal"]
    samples["viscous"] = -float(law.attrib["GammaTangential"]) * samples["slip"]
    # Two elastic materials contribute shear compliances in series.
    compliance = 0.0
    for name in (partner, "human_naked"):
        material = materials.find(f".//Material[@Id='{name}']")
        assert material is not None
        young = float(material.attrib["YoungModulus"])
        shear = float(material.attrib["ShearModulus"])
        compliance += (6 * shear - young) / (8 * shear**2)
    # The saved displacement includes the Coulomb correction.
    samples["spring"] = -samples["extension"] / compliance
    samples.to_csv("inputCSV/contact.csv")
    assert np.isfinite(samples.to_numpy()).all()
    # The normal load can drop as a shoulder leaves the ramp. Keep every sample
    # in the slip and force checks, including lightly loaded contacts.
    assert (samples["normal"] > 0).all(), samples["normal"]
    assert (samples["normal"] > (0.1 if pair else 5.0)).mean() >= 0.95
    assert (samples["overlap"] > 0).all(), samples["overlap"]
    assert (samples["translation"] > 0.005).all(), samples["translation"]
    return samples


@pytest.fixture(scope="session")
def supported_motion(df: pd.DataFrame) -> pd.DataFrame:
    """
    Check wall support and follow the mobile agent through the entire pass.

    Parameters
    ----------
    df : pd.DataFrame
        Trajectories from the completed simulation.

    Returns
    -------
    pd.DataFrame
        Motion of agent 2 at each output, including the final time.
    """
    rows = []
    for step in range(1, len(df) // 3 + 1):
        # A scheduled vertical force reversal used to pull agent 2 away at 9 s.
        source = ET.parse(f"inputXML/AgentDynamics input t={(step - 1) / 10:.1f}.xml")
        drive = source.find("./Agent[@Id='2']/Dynamics")
        assert drive is not None
        np.testing.assert_array_equal(_vector(drive, "Fp"), [0.0, 0.8])
        assert float(drive.attrib["Mp"]) == 0.0
        time = step / 10
        frame = ET.parse(f"outputXML/AgentDynamics output t={time:.1f}.xml")
        body = frame.find("./Agent[@Id='1']/Kinematics")
        assert body is not None
        x, y = _vector(body, "Position")
        file = Path(f"outputXML/AgentInteractions t={time:.1f}.xml")
        forces = ET.parse(file).getroot() if file.exists() else ET.Element("Interactions")
        wall = forces.findall("./Agent[@Id='1']/Wall[@WallId='0'][@CornerId='2']")
        load = sum(-_vector(item, "Fn")[1] for item in wall)
        assert not forces.findall("./Agent[@Id='2']/Wall"), f"Agent 2 hit a wall at {time} s"
        # Support tolerances are 1 mm for displacement, 0.25 degrees for tilt and 5 mm/s for speed.
        assert load > 20, (time, load)
        assert math.hypot(x - 2.2, y - 0.849) < 0.001, (time, x, y)
        assert abs(float(body.attrib["Theta"]) - 1.57) < math.radians(0.25)
        assert np.linalg.norm(_vector(body, "Velocity")) < 0.005
        moving = frame.find("./Agent[@Id='2']/Kinematics")
        assert moving is not None
        rows.append((time, *_vector(moving, "Position"), *_vector(moving, "Velocity"), float(moving.attrib["Theta"])))
    control = df[df["ID"] == 0]
    assert np.hypot(control["x"] - 2.735, control["y"] - 0.857).max() < 0.001
    return pd.DataFrame(rows, columns=["t", "x", "y", "vx", "vy", "theta"]).set_index("t")


@pytest.fixture(scope="session")
def free_pair(tmp_path_factory: pytest.TempPathFactory) -> pd.DataFrame:
    """
    Run the original momentum checks on a separate pair away from the wall.

    The wall reaction is an external force on the supported pair. Use the
    original one-second control with common damping for the momentum balances.
    Keep its XML files separate from the frames used to render the long test.

    Parameters
    ----------
    tmp_path_factory : pytest.TempPathFactory
        Factory for a temporary simulation directory.

    Returns
    -------
    pd.DataFrame
        Position, velocity and spin of the free pair in SI units.
    """
    work = tmp_path_factory.mktemp("free_pair")
    shutil.copytree("static", work / "static")
    shutil.copyfile("Parameters.xml", work / "Parameters.xml")
    (work / "dynamic").mkdir()
    bodies = ET.parse(work / "static/Agents.xml")
    for body in bodies.findall("Agent"):
        body.set("FloorDamping", "2.00")
        body.set("AngularDamping", "2.00")
    bodies.write(work / "static/Agents.xml")
    root = Path(__file__).resolve().parent
    driver = root / "test_push_agent_wall/contact_probe.py"
    name = "free_pair_slip" if Path.cwd().name == "test_slip_agent_agent" else Path.cwd().name
    state = ET.parse(root / "initial_agent_dynamics_files" / f"AgentDynamics_{name}.xml")
    path = work / "dynamic/AgentDynamics.xml"
    loads = {a.attrib["Id"]: a.find("Dynamics") for a in state.findall("Agent")}
    rows = []
    for step in range(10):
        if step:
            subprocess.run([sys.executable, str(driver)], cwd=work, check=True, timeout=30)
            state = ET.parse(path)
            interactions = ET.parse(work / "dynamic/AgentInteractions.xml")
            assert interactions.find("./Agent[@Id='1']/Agent[@Id='2']/Interaction") is not None
            for index in (1, 2):
                assert interactions.find(f"./Agent[@Id='{index}']/Wall") is None
        for agent in state.findall("Agent"):
            key = agent.attrib["Id"]
            motion = agent.find("Kinematics")
            assert motion is not None
            rows.append((int(key), *_vector(motion, "Position"), *_vector(motion, "Velocity"), float(motion.attrib["Omega"])))
            if step:
                drive = loads[key]
                assert drive is not None
                agent.append(drive)
        state.write(path)
    return pd.DataFrame(rows, columns=["ID", "x", "y", "vx", "vy", "omega"])
