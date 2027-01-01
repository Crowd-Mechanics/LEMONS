"""Check near-pure sliding past a five-disk agent supported by the upper wall."""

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


def test_near_pure_sliding(contacts: pd.DataFrame) -> None:
    """
    Limit rotation during sliding, allowing brief peaks at disk changes.

    Parameters
    ----------
    contacts : pd.DataFrame
        Signed tangential velocities and absolute rotational contributions.
    """
    fraction = contacts["rotation"] / contacts["translation"]
    assert (fraction < 0.05).mean() >= 0.95, fraction
    assert contacts["rotation"].sum() < 0.05 * contacts["translation"].sum()
    assert (contacts["slip"] > 0).all()


def test_sliding_friction(contacts: pd.DataFrame) -> None:
    """
    Require nonzero Coulomb friction opposing slip at every sample.

    Parameters
    ----------
    contacts : pd.DataFrame
        Contact forces and relative tangential speeds in SI units.
    """
    assert (contacts["tangential"] * contacts["slip"] < 0).all()
    np.testing.assert_allclose(contacts["tangential"], -contacts["limit"], rtol=1e-4)


def test_coasting_approach(supported_motion: pd.DataFrame) -> None:
    """
    Verify constant-load motion before impact, including every XML restart.

    With no horizontal force, velocity decays at the floor damping rate.
    Integrating that velocity also detects position rounding between calls.

    Parameters
    ----------
    supported_motion : pd.DataFrame
        Output states of the mobile agent while agent 1 stays against the wall.
    """
    approach = supported_motion.loc[:1.0]
    time = approach.index.to_numpy(dtype=float)
    rate = 0.001
    integral = -np.expm1(-rate * time) / rate
    np.testing.assert_allclose(approach["vx"], 0.044 * np.exp(-rate * time), atol=1e-9, rtol=0)
    np.testing.assert_allclose(approach["x"], 2.0 + 0.044 * integral, atol=1e-9, rtol=0)
    np.testing.assert_allclose(approach["vy"], (0.8 / 45.36) * integral, atol=1e-9, rtol=0)


def test_forward_sliding(supported_motion: pd.DataFrame, contacts: pd.DataFrame) -> None:
    """
    Require continuous forward travel with little rotation below the support.

    Parameters
    ----------
    supported_motion : pd.DataFrame
        Output states of the mobile agent while agent 1 stays against the wall.
    contacts : pd.DataFrame
        Loaded contacts indexed by their output times.
    """
    moving = supported_motion
    # Forward motion must persist even after the mobile agent leaves the support.
    assert (moving["vx"] > 0).all()
    loaded = moving.loc[contacts.index.unique()]
    assert (loaded["vx"] > loaded["vy"].abs()).all()
    assert moving["x"].iloc[-1] - moving.loc[1.0, "x"] > 0.25
    # Off-centre normal forces may rotate the sliding agent slightly.
    assert moving["theta"].abs().max() < np.deg2rad(1)


def test_pair_momentum(free_pair: pd.DataFrame) -> None:
    """
    Check that internal forces cancel for unequal masses along both axes.

    The vertical drives cancel. The horizontal drive equals twice the initial
    total momentum, balancing the common floor damping rate of 2 per second.

    Parameters
    ----------
    free_pair : pd.DataFrame
        Trajectories of the three agents.
    """
    first = free_pair[free_pair["ID"] == 1][["vx", "vy"]].to_numpy()
    second = free_pair[free_pair["ID"] == 2][["vx", "vy"]].to_numpy()
    momentum = 72.57 * first + 45.36 * second
    np.testing.assert_allclose(momentum[:, 0], 3.6288 / 2, atol=1e-4)
    np.testing.assert_allclose(momentum[:, 1], 0, atol=1e-4)
