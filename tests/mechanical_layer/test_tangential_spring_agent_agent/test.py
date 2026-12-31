"""Check near-pure rolling past a five-disk agent supported by the upper wall."""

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

import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from configuration.backup import xml_to_Chaos

#: Tolerance for the constancy of the decisional time step used throughout the simulation (s).
TIME_TOL = 1e-4
#: Maximum allowed spatial jump (m) between consecutive time steps for each agent.
MAX_SPATIAL_JUMP = 1


@pytest.fixture(scope="session")
def df() -> pd.DataFrame:
    """
    Export to CSV the XML files and load the time series once per test session.

    Returns
    -------
    pd.DataFrame
        DataFrame containing all time series.
    """
    subprocess.run(
        ["uv", "run", "python", "run_simulation.py"],
        check=True,
    )
    filenameCSV = "all_trajectories.csv"  # Name of the final CSV file we’ll generate
    PathXML = Path("inputXML")  # Folder path where the XML files are located
    PathCSV = Path("inputCSV")  # Folder path where CSV files will be saved
    PathCSV.mkdir(parents=True, exist_ok=True)  # Create directories if it doesn't exist
    xml_to_Chaos.export_XML_to_CSV(PathCSV, PathXML)
    return pd.read_csv(PathCSV / filenameCSV)


def test_time_and_position_continuity(df: pd.DataFrame) -> None:
    """
    Test time and position continuity for each agent.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame containing all time series.
    """
    required_cols = {"ID", "t", "x", "y"}
    missing = required_cols - set(df.columns)
    assert not missing, f"Missing expected columns: {missing}"

    # agent IDs with irregular time steps
    violations_missing_time: list[int] = []
    # (agent_id, list of jump distances > MAX_SPATIAL_JUMP)
    violations_big_jump: list[tuple[int, list[float]]] = []

    for agent_id, g in df.sort_values("t").groupby("ID"):
        t = g["t"].to_numpy()
        dt = np.diff(t)
        ddt = np.diff(dt)
        if not np.all(np.abs(ddt) < TIME_TOL):
            violations_missing_time.append(int(agent_id))

        x = g["x"].to_numpy()
        y = g["y"].to_numpy()
        dist = np.sqrt(np.diff(x) ** 2 + np.diff(y) ** 2)
        bad_jump_idx = np.where(dist > MAX_SPATIAL_JUMP)[0]
        if bad_jump_idx.size > 0:
            violations_big_jump.append((int(agent_id), dist[bad_jump_idx].tolist()))

    assert not violations_missing_time, f"Irregular time steps: {violations_missing_time}"
    assert not violations_big_jump, f"Large spatial jumps: {violations_big_jump}"


def test_near_pure_rolling(contacts: pd.DataFrame) -> None:
    """
    Limit cumulative slip to 1% and check that low slip persists throughout the pass.

    Parameters
    ----------
    contacts : pd.DataFrame
        Relative contact speeds and spin in SI units.
    """
    ratio = contacts["slip"].abs() / contacts["translation"]
    assert (ratio < 0.01).mean() >= 0.95, ratio
    assert contacts["slip"].abs().sum() < 0.01 * contacts["translation"].sum()
    assert (contacts["relative_spin"].abs() > 0.02).all(), contacts["relative_spin"]
    assert contacts["moving_disk"].nunique() >= 3


def test_loaded_tangential_spring(contacts: pd.DataFrame) -> None:
    """
    Check the spring law and enforce the Coulomb cap through disk changes.

    Parameters
    ----------
    contacts : pd.DataFrame
        Tangential forces and spring extensions in SI units.
    """
    force = contacts["tangential"]
    limit = contacts["limit"]
    sticking = force.abs() < 0.95 * limit
    assert sticking.mean() >= 0.95
    # A short saturation can occur when the active disk changes.
    trial = contacts["trial_spring"] + contacts["viscous"]
    np.testing.assert_allclose(force, np.clip(trial, -limit, limit), atol=0.002)
    assert (force.abs() <= limit * 1.0001).all()
    elastic = (force - contacts["viscous"])[sticking]
    assert np.sqrt(np.mean(elastic**2)) > 0.1


def test_forward_rolling(supported_motion: pd.DataFrame) -> None:
    """
    Require forward travel and at least a quarter turn under the support.

    Parameters
    ----------
    supported_motion : pd.DataFrame
        Output states of the mobile agent while agent 1 stays against the wall.
    """
    moving = supported_motion
    assert (moving["vx"] > moving["vy"].abs()).all()
    assert moving["x"].iloc[-1] - moving.loc[1.0, "x"] > 0.25
    # A forward roll must not rock back when the supporting disk changes.
    assert (moving.loc[1.1:, "theta"].diff().dropna() >= 0).all()
    assert moving["theta"].iloc[-1] - moving.loc[1.0, "theta"] > np.pi / 2


def test_pair_angular_momentum(free_pair: pd.DataFrame) -> None:
    """
    Balance intrinsic and orbital angular momentum about the initial centre of agent 1.

    The pair has a common translational and angular damping rate of 2 per
    second. Internal contact torques cancel when both orbital terms are included.

    Parameters
    ----------
    free_pair : pd.DataFrame
        Trajectories sampled every 0.1 seconds.
    """
    angular = np.zeros(10)
    driving = np.zeros(10)
    for agent, mass, inertia, fx, fy in [(1, 72.57, 1.39, 0, -15), (2, 45.36, 0.52, 3.6288, 15)]:
        g = free_pair[free_pair["ID"] == agent]
        x = g["x"].to_numpy() - 2.15
        y = g["y"].to_numpy() - 0.720
        angular += mass * (x * g["vy"].to_numpy() - y * g["vx"].to_numpy()) + inertia * g["omega"].to_numpy()
        driving += x * fy - y * fx

    # Trapezoidal integration of the external torque, including damping.
    torque = driving - 2 * angular
    impulse = 0.05 * (torque[1:] + torque[:-1])
    np.testing.assert_allclose(np.diff(angular), impulse, atol=5e-4)
