"""Isolated measurements on the five-disk agent against the right wall."""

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

import ctypes
import math
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# (Young modulus, shear modulus) of concrete and bare skin in static/Materials.xml.
MODULI = ((1.70e10, 7.10e9), (2.60e6, 7.50e5))
KN = 1 / sum((4 * g - e) / (4 * g**2) for e, g in MODULI)
KT = 1 / sum((6 * g - e) / (8 * g**2) for e, g in MODULI)
OVERLAP = 1e-4


def probe(
    directory: Path,
    *,
    angle: float = 0.0,
    preload: float = 0.0,
    speed: float = 0.0,
    step: float = 1e-6,
    duration: float = 1e-6,
    free: bool = False,
) -> tuple[ET.Element, ET.Element | None]:
    """
    Advance the original five-disk agent once in an isolated working directory.

    Parameters
    ----------
    directory : Path
        Empty temporary directory for XML input and output.
    angle : float
        Initial body angle in radians.
    preload : float
        Initial vertical spring extension in metres.
    speed : float
        Initial vertical speed in metres per second.
    step : float
        Mechanical time step in seconds.
    duration : float
        Requested duration of one call in seconds.
    free : bool
        Start away from the wall at constant horizontal velocity.

    Returns
    -------
    tuple[ET.Element, ET.Element | None]
        Final kinematics and the contact with the right wall, if saved.
    """
    script = Path(__file__).resolve()
    static = script.parent / "static"
    for name in ("Agents.xml", "Geometry.xml"):
        shutil.copyfile(static / name, directory / name)
    # The push scenario is frictionless. A preload needs the existing sticking wall law.
    source = script.parent.parent / "test_tangential_spring_agent_wall/static" if preload else static
    shutil.copyfile(source / "Materials.xml", directory / "Materials.xml")
    (directory / "Parameters.xml").write_text(
        f'<Parameters><Directories Static="./" Dynamic="./"/><Times TimeStep="{duration}" TimeStepMechanical="{step}"/></Parameters>'
    )
    # Only disk 2 should touch x = 2. Its centre lies 15 mm ahead of the mass centre.
    x = 2 - 0.131 - 0.015 * math.cos(angle) + OVERLAP
    vx, drive = 0.0, 0.0
    if free:
        x, vx, drive = 1.0, 1.0, 90.72
    (directory / "AgentDynamics.xml").write_text(
        f'<Agents><Agent Id="0"><Kinematics Position="{x},1" Velocity="{vx},{speed}" Theta="{angle}" Omega="0"/>'
        f'<Dynamics Fp="{drive},0" Mp="0"/></Agent></Agents>'
    )
    history = directory / "AgentInteractions.xml"
    if preload:
        history.write_text(
            '<Interactions><Agent Id="0"><Wall ShapeId="2" WallId="0" CornerId="1" '
            f'TangentialRelativeDisplacement="0,{preload}"/></Agent></Interactions>'
        )
    # The library caches static data, so each experiment needs a fresh process.
    subprocess.run([sys.executable, str(script)], cwd=directory, check=True, timeout=30)
    state = ET.parse(directory / "AgentDynamics.xml").find("Agent/Kinematics")
    assert state is not None
    # A released contact has no history file. A loaded normal contact still does.
    if free or not history.exists():
        return state, None
    walls = ET.parse(history).findall("Agent/Wall")
    assert len(walls) == 1 and walls[0].get("ShapeId") == "2" and walls[0].get("CornerId") == "1"
    return state, walls[0]


if __name__ == "__main__":
    build = Path(__file__).resolve().parents[3] / "src" / "mechanical_layer" / "build"
    suffix = ".dylib" if sys.platform == "darwin" else ".so"
    engine = ctypes.CDLL(str(build / ("libCrowdMechanics" + suffix))).CrowdMechanics
    engine.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    engine.restype = ctypes.c_int
    arguments = (ctypes.c_char_p * 5)(b"Parameters.xml", b"Materials.xml", b"Geometry.xml", b"Agents.xml", b"AgentDynamics.xml")
    status = engine(arguments)
    if status:
        # Distinguish an error returned to Python from a process exit inside C++.
        print(f"CrowdMechanics returned {status}", file=sys.stderr)
    sys.exit(status)
