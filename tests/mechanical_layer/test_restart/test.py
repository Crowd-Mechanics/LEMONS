"""
Check contact histories and mechanical substeps using isolated calls to the engine.

The temporary scenes reuse the five-disk geometries and contact laws from the
mechanical tests. Only the compiled library and the repository inputs are required.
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
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "test_push_agent_wall/contact_probe.py"
# Index of the template body, x, y, vx and vy, in SI units.
Body = tuple[int, float, float, float, float]


def _prepare(folder: Path, bodies: list[Body], duration: float = 5e-6, step: float = 5e-6, *, sliding: bool = False) -> None:
    """
    Copy the five-disk models and build a temporary input scene.

    Parameters
    ----------
    folder : Path
        Empty test directory.
    bodies : list of tuple
        Template index, position and velocity for each pedestrian.
    duration : float
        Requested simulation duration in seconds.
    step : float
        Mechanical step in seconds.
    sliding : bool
        Select the low-friction agent pair for the Coulomb test.
    """
    partner = "wall" if len(bodies) == 1 else "agent"
    geometry = ROOT / f"test_push_agent_{partner}/static"
    law = f"test_slip_agent_{partner}" if partner == "wall" or sliding else "test_tangential_spring_agent_agent"
    shutil.copyfile(geometry / "Geometry.xml", folder / "Geometry.xml")
    shutil.copyfile(ROOT / law / "static/Materials.xml", folder / "Materials.xml")
    templates = ET.parse(geometry / "Agents.xml").findall("Agent")
    agents = ET.Element("Agents")
    state = ET.Element("Agents")
    for i, (index, x, y, vx, vy) in enumerate(bodies):
        body = deepcopy(templates[index])
        body.set("Id", str(i))
        agents.append(body)
        agent = ET.SubElement(state, "Agent", Id=str(i))
        ET.SubElement(agent, "Kinematics", Position=f"{x},{y}", Velocity=f"{vx},{vy}", Theta="0", Omega="0")
        ET.SubElement(agent, "Dynamics", Fp="0,0", Mp="0")
    ET.ElementTree(agents).write(folder / "Agents.xml")
    ET.ElementTree(state).write(folder / "AgentDynamics.xml")
    (folder / "Parameters.xml").write_text(
        f'<Parameters><Directories Static="./" Dynamic="./"/><Times TimeStep="{duration}" TimeStepMechanical="{step}"/></Parameters>'
    )


def _advance(folder: Path, *, error: str | None = None) -> None:
    """
    Run one call of the C++ engine using the repository's Python driver.

    Parameters
    ----------
    folder : Path
        Scenario directory with the five XML inputs.
    error : str or None
        Expected diagnostic for an invalid parameter file.
    """
    result = subprocess.run([sys.executable, str(PROBE)], cwd=folder, capture_output=True, text=True, timeout=30)
    if error is None:
        assert result.returncode == 0, result.stderr or result.stdout
    else:
        assert result.returncode == 1 and error in result.stderr, result.stderr


def _pair(y: float, speed: float) -> list[Body]:
    """
    Place two pedestrians so only their frontal disks touch.

    Parameters
    ----------
    y : float
        Vertical position in metres.
    speed : float
        Tangential speed of the left pedestrian in metres per second.

    Returns
    -------
    list of tuple
        States with 0.1 mm overlap on disk 2. The two disk offsets cancel.
    """
    return [(0, 0.8, y, 0, speed), (1, 0.8 + 0.144 + 0.150 - 1e-4, y, 0, 0)]


@pytest.mark.parametrize("inactive", [False, True])
def test_local_disk_ids(tmp_path: Path, inactive: bool) -> None:
    """
    Require the same disk identifiers with or without a distant pedestrian.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene.
    inactive : bool
        Insert an immobile pedestrian before the two contacting agents.
    """
    bodies = _pair(1.0, 0.01)
    if inactive:
        bodies.insert(0, (0, 1.60, 1.60, 0, 0))
    _prepare(tmp_path, bodies)
    _advance(tmp_path)
    tree = ET.parse(tmp_path / "AgentInteractions.xml")
    first = int(inactive)
    item = tree.find(f"./Agent[@Id='{first}']/Agent[@Id='{first + 1}']/Interaction")
    assert item is not None
    ids = item.get("ParentShape"), item.get("ChildShape")
    assert ids == ("2", "2")


@pytest.mark.parametrize("wall", [False, True])
def test_normal_contact(tmp_path: Path, wall: bool) -> None:
    """
    Keep a loaded contact even when its tangential spring is exactly relaxed.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene with 0.1 mm initial overlap.
    wall : bool
        Use the right wall or a second pedestrian.
    """
    _prepare(tmp_path, [(0, 2 - 0.131 - 0.015 + 1e-4, 1, 0, 0)] if wall else _pair(1.0, 0))
    _advance(tmp_path)
    contact = ET.parse(tmp_path / "AgentInteractions.xml").find("./Agent/Wall" if wall else "./Agent/Agent/Interaction")
    assert contact is not None
    assert math.hypot(*map(float, contact.attrib["Fn"].split(","))) > 0
    assert tuple(map(float, contact.attrib["Ft"].split(","))) == (0, 0)
    assert tuple(map(float, contact.attrib["TangentialRelativeDisplacement"].split(","))) == (0, 0)


def test_release_last_contact(tmp_path: Path) -> None:
    """
    Clear the spring history even when no pedestrian remains mechanically active.

    Parameters
    ----------
    tmp_path : Path
        Shared directory for a loaded pair and the subsequent separated state.
    """
    _prepare(tmp_path, _pair(1.0, 0.1))
    _advance(tmp_path)
    history = tmp_path / "AgentInteractions.xml"
    assert history.is_file()
    # Reset only the scene inputs. Keep the previous XML history for the engine.
    _prepare(tmp_path, [(0, 0.55, 0.55, 0, 0), (1, 1.45, 1.45, 0, 0)])
    _advance(tmp_path)
    assert not history.exists()


def test_invalid_history_returns_to_caller(tmp_path: Path) -> None:
    """
    Report an unreadable contact history without terminating the Python caller.

    Parameters
    ----------
    tmp_path : Path
        Active contact with an incomplete restart file.
    """
    _prepare(tmp_path, _pair(1.0, 0.01))
    state = tmp_path / "AgentDynamics.xml"
    original = state.read_bytes()
    (tmp_path / "AgentInteractions.xml").write_text("<Interactions/>")
    _advance(tmp_path, error="CrowdMechanics returned 1")
    assert state.read_bytes() == original


def test_mixed_restart(tmp_path: Path) -> None:
    """
    Restart two pairs with simultaneous normal and tangential contacts.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene. The first pair has zero tangential displacement.
    """
    _prepare(tmp_path, _pair(0.65, 0.0) + _pair(1.35, 0.01))
    _advance(tmp_path)
    path = tmp_path / "AgentInteractions.xml"
    contacts = ET.parse(path).findall(".//Interaction")
    assert len(contacts) == 2
    # Restore the same external forces, leaving the interaction file untouched.
    dynamics = ET.parse(tmp_path / "AgentDynamics.xml")
    for agent in dynamics.findall("Agent"):
        ET.SubElement(agent, "Dynamics", Fp="0,0", Mp="0")
    dynamics.write(tmp_path / "AgentDynamics.xml")
    _advance(tmp_path)
    assert len(ET.parse(path).findall(".//Interaction")) == 2


@pytest.mark.parametrize("duration", [0.1, 0.04])
def test_elapsed_time(tmp_path: Path, duration: float) -> None:
    """
    Recover elapsed time from free decay with a damping rate of one per second.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene, with no wall contact.
    duration : float
        Duration in seconds. Both cases are integer multiples of 5 microseconds.
    """
    _prepare(tmp_path, [(0, 1, 1, 1, 0)], duration)
    _advance(tmp_path)
    state = ET.parse(tmp_path / "AgentDynamics.xml").find("./Agent/Kinematics")
    assert state is not None
    vx = float(state.attrib["Velocity"].split(",")[0])
    elapsed = -math.log(vx)
    assert elapsed == pytest.approx(duration, abs=1e-10, rel=0)


@pytest.mark.parametrize(
    ("duration", "step", "error"),
    [(0.0, 5e-6, "finite and positive"), (0.04, 0.0, "finite and positive"), (12.5e-6, 5e-6, "integer multiple")],
)
def test_invalid_steps(tmp_path: Path, duration: float, step: float, error: str) -> None:
    """
    Reject invalid time intervals before advancing the simulation.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene.
    duration : float
        Call duration in seconds.
    step : float
        Mechanical substep in seconds.
    error : str
        Diagnostic identifying the invalid parameters.
    """
    _prepare(tmp_path, [(0, 1, 1, 1, 0)], duration, step)
    _advance(tmp_path, error=error)


@pytest.mark.parametrize("wall", [False, True])
def test_saved_spring_after_sliding(tmp_path: Path, wall: bool) -> None:
    """
    Check that the saved spring gives the actual force after Coulomb saturation.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene with zero viscous tangential force and finite friction.
    wall : bool
        Use the right wall or a second pedestrian.
    """
    bodies: list[Body] = [(0, 2 - 0.131 - 0.015 + 1e-4, 1, 0, 0.25)] if wall else _pair(1.0, 0.25)
    _prepare(tmp_path, bodies, sliding=True)
    _advance(tmp_path)
    item = ET.parse(tmp_path / "AgentInteractions.xml").find("./Agent/Wall" if wall else "./Agent/Agent/Interaction")
    assert item is not None
    partner = "concrete" if wall else "human_naked"
    materials = ET.parse(tmp_path / "Materials.xml")
    contact = materials.find(f".//Contact[@Id1='{partner}'][@Id2='human_naked']")
    assert contact is not None and float(contact.attrib["GammaTangential"]) == 0
    compliance = 0.0
    for name in (partner, "human_naked"):
        material = materials.find(f".//Material[@Id='{name}']")
        assert material is not None
        e, g = float(material.attrib["YoungModulus"]), float(material.attrib["ShearModulus"])
        compliance += (6 * g - e) / (8 * g**2)
    ft = float(item.attrib["Ft"].split(",")[1])
    fn = abs(float(item.attrib["Fn"].split(",")[0]))
    extension = float(item.attrib["TangentialRelativeDisplacement"].split(",")[1])
    assert -ft == pytest.approx(fn * float(contact.attrib["KineticFriction"]), rel=1e-5)
    assert -extension / compliance == pytest.approx(ft, rel=1e-5)


def _triple(swap: bool) -> list[Body]:
    """
    Make the central pedestrian touch the two others on three disk pairs.

    Parameters
    ----------
    swap : bool
        Exchange the two neighbours in the input order.

    Returns
    -------
    list of tuple
        The central agent touches the right neighbour twice and the left one once.
    """
    right: Body = (0, 1.263885, 1.240622, 0, 0)
    left: Body = (0, 0.7154, 1.1, 0, 0)
    return [(0, 1, 1, 0, 0.01), *([left, right] if swap else [right, left])]


def test_multi_contact_export(tmp_path: Path) -> None:
    """
    Compare every exported partner with the five-disk geometry after one step.

    Parameters
    ----------
    tmp_path : Path
        Temporary scene with the three pedestrians.
    """
    _prepare(tmp_path, _triple(False))
    _advance(tmp_path)
    bodies = ET.parse(tmp_path / "Agents.xml").findall("Agent")
    states = ET.parse(tmp_path / "AgentDynamics.xml")
    disks = []
    for body in bodies:
        motion = states.find(f"./Agent[@Id='{body.attrib['Id']}']/Kinematics")
        assert motion is not None
        x, y = map(float, motion.attrib["Position"].split(","))
        theta = float(motion.attrib["Theta"])
        c, s = math.cos(theta), math.sin(theta)
        group = []
        for disk in body.findall("Shape"):
            u, v = map(float, disk.attrib["Position"].split(","))
            group.append(((x + c * u - s * v, y + s * u + c * v), float(disk.attrib["Radius"])))
        disks.append(group)
    # In this short, loaded step all three overlaps are compressive.
    # In general, a positive overlap alone would not imply a positive normal force.
    expected = sorted(
        (j, a, b)
        for j in (1, 2)
        for a, (p, r) in enumerate(disks[0])
        for b, (q, radius) in enumerate(disks[j])
        if math.dist(p, q) < r + radius
    )
    assert expected == [(1, 1, 4), (1, 2, 4), (2, 1, 2)]
    history = ET.parse(tmp_path / "AgentInteractions.xml")
    actual = sorted(
        (int(other.attrib["Id"]), int(item.attrib["ParentShape"]), int(item.attrib["ChildShape"]))
        for other in history.findall("./Agent[@Id='0']/Agent")
        for item in other.findall("Interaction")
    )
    assert actual == expected


def test_neighbour_order_after_restart(tmp_path: Path) -> None:
    """
    Require equal centre velocities before and after restarting a relabelled scene.

    Parameters
    ----------
    tmp_path : Path
        Temporary directory containing both versions of the same scene.
    """
    velocities = []
    for swap in (False, True):
        folder = tmp_path / str(swap)
        folder.mkdir()
        _prepare(folder, _triple(swap), duration=0.001)
        history = []
        for _ in range(2):
            _advance(folder)
            path = folder / "AgentDynamics.xml"
            dynamics = ET.parse(path)
            motion = dynamics.find("./Agent[@Id='0']/Kinematics")
            assert motion is not None
            history.append(tuple(map(float, motion.attrib["Velocity"].split(","))))
            for agent in dynamics.findall("Agent"):
                ET.SubElement(agent, "Dynamics", Fp="0,0", Mp="0")
            dynamics.write(path)
        velocities.append(history)
    differences = [math.dist(a, b) for a, b in zip(*velocities, strict=True)]
    assert differences[0] < 1e-10
    assert differences[1] < 1e-10


@pytest.mark.parametrize(("partner", "step"), [("wall", 1e-6), ("agent", 1e-6), ("wall", 1e-7), ("agent", 1e-7), ("corner", 1e-6)])
def test_preloaded_spring(tmp_path: Path, partner: str, step: float) -> None:
    """
    Advance a sticking spring once and keep its extension in the contact plane.

    Parameters
    ----------
    tmp_path : Path
        Temporary inputs including a previously loaded spring.
    partner : str
        Second agent, flat wall or endpoint of a finite wall.
    step : float
        Duration of one mechanical step in seconds.
    """
    speed = 0.01
    preload = 1e-8
    pair = partner == "agent"
    bodies: list[Body] = _pair(1.0, speed) if pair else [(0, 2 - 0.131 - 0.015 + 1e-4, 1, 0, speed)]
    _prepare(tmp_path, bodies, duration=step, step=step)
    if partner == "corner":
        # The contact starts at the endpoint. Its normal rotates as the agent moves up.
        (tmp_path / "Geometry.xml").write_text(
            '<Geometry><Dimensions Lx="2" Ly="2"/><Wall Id="0" MaterialId="concrete">'
            '<Corner Coordinates="2,0.7"/><Corner Coordinates="2,0.8"/><Corner Coordinates="2,1"/></Wall></Geometry>'
        )
    history = tmp_path / "AgentInteractions.xml"
    root = ET.Element("Interactions")
    parent = ET.SubElement(root, "Agent", Id="0")
    if pair:
        child = ET.SubElement(parent, "Agent", Id="1")
        item = ET.SubElement(child, "Interaction", ParentShape="2", ChildShape="2")
    else:
        shutil.copyfile(ROOT / "test_tangential_spring_agent_wall/static/Materials.xml", tmp_path / "Materials.xml")
        item = ET.SubElement(parent, "Wall", ShapeId="2", WallId="0", CornerId="1")
    item.set("TangentialRelativeDisplacement", f"0,{preload}")
    ET.ElementTree(root).write(history)
    _advance(tmp_path)

    contact = ET.parse(history).find("./Agent/Agent/Interaction" if pair else "./Agent/Wall[@CornerId='1']")
    assert contact is not None
    sx, sy = map(float, contact.attrib["TangentialRelativeDisplacement"].split(","))
    # Over at most one microsecond the change in tangential speed is below 0.1%.
    assert (sy - preload) / (speed * step) == pytest.approx(1.0, abs=1e-3)
    if partner == "corner":
        fx, fy = map(float, contact.attrib["Fn"].split(","))
        assert fx < 0 < fy
        assert sx / sy == pytest.approx(-fy / fx, rel=1e-5, abs=1e-14)


@pytest.mark.parametrize("rates", [(1.0, 10.0), (10.0, 1.0), (2.0, 2.0)])
def test_contact_impulse(tmp_path: Path, rates: tuple[float, float]) -> None:
    """
    Check action and reaction after subtracting each body's floor drag.

    Parameters
    ----------
    tmp_path : Path
        Isolated XML directory.
    rates : tuple of float
        Floor damping rates in inverse seconds for the two pedestrians.
    """
    dt = 5e-6
    bodies = _pair(1.0, 0)
    bodies[0] = (0, 0.8, 1.0, 0.1, 0)
    _prepare(tmp_path, bodies, duration=dt, step=dt)
    agents = ET.parse(tmp_path / "Agents.xml")
    for body, rate in zip(agents.findall("Agent"), rates, strict=True):
        body.set("FloorDamping", str(rate))
    agents.write(tmp_path / "Agents.xml")
    _advance(tmp_path)
    final = ET.parse(tmp_path / "AgentDynamics.xml")
    forces = []
    for body, rate, vx0 in zip(agents.findall("Agent"), rates, (0.1, 0.0), strict=True):
        motion = final.find(f"./Agent[@Id='{body.attrib['Id']}']/Kinematics")
        assert motion is not None
        vx = float(motion.attrib["Velocity"].split(",")[0])
        # Verlet uses a trapezoidal quadrature for the external floor drag.
        forces.append(float(body.attrib["Mass"]) * ((vx - vx0) / dt + rate * (vx + vx0) / 2))
    assert forces[0] < 0 < forces[1]  # An unnoticed loss of contact must fail too.
    assert abs(sum(forces)) < 1e-7
