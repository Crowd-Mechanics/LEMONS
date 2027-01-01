# Running `CrowdMechanics`

Build the shared library under `src/mechanical_layer/build`. Run either example from the repository root with the five [XML inputs](./use_mechanical_layer.md). Use a fresh copy of the dynamic files for each independent run. The engine replaces `AgentDynamics.xml` and manages `AgentInteractions.xml` in the dynamic directory.

The entry point takes five filenames in the order shown below. The first is the path to `Parameters.xml`. The other four are relative to its configured static and dynamic directories. A zero return code indicates success.

## Python

Save this example as `run.py` and run `uv run python run.py /path/to/Parameters.xml` on Linux or macOS.

```python
import ctypes
import os
import sys
from pathlib import Path

suffix = ".dylib" if sys.platform == "darwin" else ".so"
library = Path("src/mechanical_layer/build") / ("libCrowdMechanics" + suffix)
engine = ctypes.CDLL(str(library.resolve())).CrowdMechanics
engine.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
engine.restype = ctypes.c_int

files = (ctypes.c_char_p * 5)(
    os.fsencode(Path(sys.argv[1]).resolve()),
    b"Materials.xml",
    b"Geometry.xml",
    b"Agents.xml",
    b"AgentDynamics.xml",
)
if engine(files) != 0:
    raise SystemExit("CrowdMechanics failed")
```

## C++

Save this example as `run.cpp`. The C interface accepts `char**`, so the filenames are stored in writable arrays.

```c++
#include "CrowdMechanics.h"

int main(int argc, char** argv)
{
    if (argc != 2)
        return 1;
    char materials[] = "Materials.xml";
    char geometry[] = "Geometry.xml";
    char agents[] = "Agents.xml";
    char dynamics[] = "AgentDynamics.xml";
    char* files[] = {argv[1], materials, geometry, agents, dynamics};
    return CrowdMechanics(files);
}
```

On Linux or macOS, the following command records the build directory in the executable's runtime search path.

```bash
layer="$PWD/src/mechanical_layer"
c++ -std=c++20 -I"$layer/include" -I"$layer/3rdparty/tinyxml" run.cpp \
    -L"$layer/build" -Wl,-rpath,"$layer/build" -lCrowdMechanics -o run
./run /path/to/Parameters.xml
```

## Consecutive calls

Each call advances one `TimeStep`. Before calling again, add a `Dynamics` element with the next `Fp` and `Mp` to each output agent, matching it by `Id`. Leave the interaction history untouched. The four sliding and rolling drivers restore the same loads at every call. A controller can supply new loads instead.

After initialization, the library retains the static scene in memory. Start a fresh process when switching agents, materials or geometry. The isolated tests use a new process and a temporary directory for each independent scene.
