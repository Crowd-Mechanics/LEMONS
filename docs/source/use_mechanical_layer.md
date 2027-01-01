# Tutorial for the ```CrowdMechanics``` engine

The purpose of the engine is to take a configuration of agents, who may or may not have obstacles around, and evolve their position given driving forces and torques, duly handling possible collisions.

The [calling examples](./run_mechanical_layer.md) pass five filenames to `CrowdMechanics`. The engine reads `Parameters.xml` on each call. The three static inputs are `Materials.xml`, `Geometry.xml` and `Agents.xml`. The fifth file, `AgentDynamics.xml`, holds the current motion and driving loads. The library overwrites it with the end state.

The separate `AgentInteractions.xml` file preserves contact history between calls. The engine manages it automatically in the dynamic directory. Keep it with the corresponding dynamic state when resuming a simulation.

All fields use SI units, including metres, seconds, radians, newtons and newton-metres. The library uses [tinyxml2](http://leethomason.github.io/tinyxml2/index.html) to parse XML.

## Static information

### Parameters
The layout is the following:
```xml
<?xml version="1.0" encoding="utf-8"?>
<Parameters>
    <Directories Static="/AbsolutePathToStatic/" Dynamic="/AbsolutePathToDynamic/"/>
    <Times TimeStep="0.1" TimeStepMechanical="1e-5"/>
</Parameters>
```
The `Directories` attributes `Static` and `Dynamic` are directory prefixes. Include the trailing separator. The tests use `./static/` and `./dynamic/` relative to the caller's working directory. Absolute paths also work.

In `Times`, `TimeStep` is the duration of one call. `TimeStepMechanical` is the substep used by the mechanical integrator.

Both time intervals must be finite and positive. `TimeStep` must be an integer multiple of `TimeStepMechanical` within floating-point roundoff. The library rejects an incomplete last substep before advancing the agents.

### Materials
```xml
<?xml version="1.0" encoding="utf-8"?>
<Materials>
    <Intrinsic>
        <Material Id="concrete" YoungModulus="1.70e+10" ShearModulus="7.10e+09"/>
        <Material Id="human_clothes" YoungModulus="3.05e+06" ShearModulus="1.02e+06"/>
        <Material Id="human_naked" YoungModulus="2.60e+06" ShearModulus="7.50e+05"/>
    </Intrinsic>
    <Binary>
        <Contact Id1="concrete" Id2="concrete" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
        <Contact Id1="concrete" Id2="human_clothes" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
        <Contact Id1="concrete" Id2="human_naked" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
        <Contact Id1="human_clothes" Id2="human_clothes" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
        <Contact Id1="human_clothes" Id2="human_naked" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
        <Contact Id1="human_naked" Id2="human_naked" GammaNormal="1.30e+04" GammaTangential="1.30e+04" KineticFriction="0.50"/>
    </Binary>
</Materials>
```
- (*mandatory*) ```<Materials>``` and its closing tag ```</Materials>``` enclose all data.
- (*mandatory*) ```<Intrinsic>``` and its closing tag ```</Intrinsic>``` enclose the intrinsic properties of the materials:
  - (*mandatory*) One ```<Material>``` tag per material, with the fields
    - (*mandatory*, *unique*) ```Id``` (type ```std::string```) is an identifier for the material;
    - (*optional*) ```Name``` is unused by the library;
    - (*mandatory*) ```YoungModulus``` (type ```double```) is the value of Young's modulus {math}`E`;
    - (*mandatory*) ```ShearModulus``` (type ```double```) is the value of the shear modulus {math}`G`.
- (*mandatory*) ```<Binary>``` and its closing tag ```</Binary>``` enclose the binary properties of the materials, ie the physical quantities related to the contact of two materials:
  - (*mandatory*) One ```<Contact>``` tag per couple. <span style="color: red">All couples should be given</span>. The following fields are expected:
    - (*mandatory*) ```Id1``` and ```Id2``` (type ```std::string```) identify the two materials;
    - (*mandatory*) ```GammaNormal``` is the value of the normal damping factor {math}`\Gamma_{\rm n}` ;
    - (*mandatory*) ```GammaTangential``` is the value of the tangential damping factor {math}`\Gamma_{\rm t}` ;
    - (*mandatory*) ```KineticFriction``` is the value of the kinetic friction coefficient {math}`\mu_{\rm dyn}`.

### Geometry
The Geometry file gives the dimensions of the area in which the simulation takes place, as well as information about obstacles.
Each **Wall** is an ordered sequence of **Corners**. Each consecutive pair of corners defines a wall segment.
<tr>
  <td align="center" style="width:100%;">
    <img src="./_static/walls_LEMONS_project.png" width="450" alt="An example of Geometry" style="display:block; margin:auto;">
  </td>
</tr>

```xml
<?xml version="1.0" encoding="utf-8"?>
<Geometry>
    <Dimensions Lx="11.57" Ly="4.7"/>
    <Wall Id="0" MaterialId="concrete">
        <Corner Coordinates="0.0,0.0"/>
        <Corner Coordinates="0.0,4.7"/>
        <Corner Coordinates="11.57,4.7"/>
        <Corner Coordinates="11.57,0.0"/>
        <Corner Coordinates="0.0,0.0"/>
    </Wall>
    <Wall Id="1" MaterialId="concrete">
        <Corner Coordinates="5.0,2.15"/>
        <Corner Coordinates="6.0,2.65"/>
        <Corner Coordinates="5.0,2.95"/>
        <Corner Coordinates="5.5,2.65"/>
        <Corner Coordinates="5.0,2.15"/>
    </Wall>
</Geometry>
```
- (*mandatory*) ```<Geometry>``` and its closing tag ```</Geometry>``` enclose all data.
  - (*mandatory*) ```<Dimensions>``` contain the dimensions of the rectangular domain:
    - (*mandatory*) ```Lx``` (type ```double```) is the length of the domain along the x-axis;
    - (*mandatory*) ```Ly``` (type ```double```) is the length of the domain along the y-axis.
  - (*mandatory*) One ```<Wall>``` tag per wall, with the field
    - (*mandatory*) `MaterialId` must identify a material declared in the [materials file](#materials).
    - (*mandatory*) ```Corner``` tags: at least two of them must be present. Each one contains the *mandatory* field ```Coordinates``` (type ```std::pair<double>```).
  - (*mandatory*) A closing ```</Wall>``` tag after the list of corners.

Note that in the example, the first wall is actually enclosing the whole domain and thus acts as a strict boundary.

### Agents
```xml
<?xml version="1.0" encoding="utf-8"?>
<Agents>
    <Agent Type="pedestrian" Id="0" Mass="90.72" Height="1.83" MomentOfInertia="2.05" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.098" MaterialId="human_naked" Position="-0.017,0.164"/>
        <Shape Type="disk" Radius="0.134" MaterialId="human_naked" Position="0.010,0.072"/>
        <Shape Type="disk" Radius="0.141" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.134" MaterialId="human_naked" Position="0.010,-0.072"/>
        <Shape Type="disk" Radius="0.098" MaterialId="human_naked" Position="-0.017,-0.164"/>
    </Agent>
    <Agent Type="pedestrian" Id="1" Mass="68.04" Height="1.75" MomentOfInertia="1.18" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.069" MaterialId="human_naked" Position="-0.017,0.167"/>
        <Shape Type="disk" Radius="0.095" MaterialId="human_naked" Position="0.010,0.073"/>
        <Shape Type="disk" Radius="0.100" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.095" MaterialId="human_naked" Position="0.010,-0.073"/>
        <Shape Type="disk" Radius="0.069" MaterialId="human_naked" Position="-0.017,-0.167"/>
    </Agent>
    <Agent Type="pedestrian" Id="2" Mass="74.39" Height="1.80" MomentOfInertia="1.39" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.084" MaterialId="human_naked" Position="-0.017,0.156"/>
        <Shape Type="disk" Radius="0.116" MaterialId="human_naked" Position="0.010,0.069"/>
        <Shape Type="disk" Radius="0.121" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.116" MaterialId="human_naked" Position="0.010,-0.069"/>
        <Shape Type="disk" Radius="0.084" MaterialId="human_naked" Position="-0.017,-0.156"/>
    </Agent>
    <Agent Type="pedestrian" Id="3" Mass="115.67" Height="1.83" MomentOfInertia="2.97" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.102" MaterialId="human_naked" Position="-0.017,0.180"/>
        <Shape Type="disk" Radius="0.140" MaterialId="human_naked" Position="0.010,0.079"/>
        <Shape Type="disk" Radius="0.146" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.140" MaterialId="human_naked" Position="0.010,-0.079"/>
        <Shape Type="disk" Radius="0.102" MaterialId="human_naked" Position="-0.017,-0.180"/>
    </Agent>
    <Agent Type="pedestrian" Id="4" Mass="91.17" Height="1.83" MomentOfInertia="1.89" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.088" MaterialId="human_naked" Position="-0.017,0.165"/>
        <Shape Type="disk" Radius="0.122" MaterialId="human_naked" Position="0.010,0.073"/>
        <Shape Type="disk" Radius="0.127" MaterialId="human_naked" Position="0.015,-0.000"/>
        <Shape Type="disk" Radius="0.122" MaterialId="human_naked" Position="0.010,-0.073"/>
        <Shape Type="disk" Radius="0.088" MaterialId="human_naked" Position="-0.017,-0.165"/>
    </Agent>
    <Agent Type="pedestrian" Id="5" Mass="87.54" Height="1.90" MomentOfInertia="1.90" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.088" MaterialId="human_naked" Position="-0.017,0.173"/>
        <Shape Type="disk" Radius="0.122" MaterialId="human_naked" Position="0.010,0.076"/>
        <Shape Type="disk" Radius="0.127" MaterialId="human_naked" Position="0.015,-0.000"/>
        <Shape Type="disk" Radius="0.122" MaterialId="human_naked" Position="0.010,-0.076"/>
        <Shape Type="disk" Radius="0.088" MaterialId="human_naked" Position="-0.017,-0.173"/>
    </Agent>
    <Agent Type="pedestrian" Id="6" Mass="95.25" Height="1.73" MomentOfInertia="2.33" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.104" MaterialId="human_naked" Position="-0.017,0.168"/>
        <Shape Type="disk" Radius="0.143" MaterialId="human_naked" Position="0.010,0.074"/>
        <Shape Type="disk" Radius="0.149" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.143" MaterialId="human_naked" Position="0.010,-0.074"/>
        <Shape Type="disk" Radius="0.104" MaterialId="human_naked" Position="-0.017,-0.168"/>
    </Agent>
    <Agent Type="pedestrian" Id="7" Mass="98.88" Height="1.68" MomentOfInertia="2.41" FloorDamping="2.00" AngularDamping="2.00">
        <Shape Type="disk" Radius="0.104" MaterialId="human_naked" Position="-0.017,0.168"/>
        <Shape Type="disk" Radius="0.143" MaterialId="human_naked" Position="0.010,0.074"/>
        <Shape Type="disk" Radius="0.149" MaterialId="human_naked" Position="0.015,0.000"/>
        <Shape Type="disk" Radius="0.143" MaterialId="human_naked" Position="0.010,-0.074"/>
        <Shape Type="disk" Radius="0.104" MaterialId="human_naked" Position="-0.017,-0.168"/>
    </Agent>
</Agents>
```

- (*mandatory*) ```<Agents>``` and its closing tag ```</Agents>``` enclose all data.
  - (*mandatory*) ```<Agent>``` and its closing tag ```</Agent>``` enclose each agent. It contains the following fields:
    - (*optional*, *unused*) ```Type``` is unused for now since the current version only handles pedestrians, but we mention it since we are working on adapting the model to other active modes.
    - (*mandatory*, *unique*) ```Id``` (type ```std::string```) is a unique Id for the agent;
    - (*mandatory*) ```Mass``` (type ```double```) is the mass (in {math}`\rm kg`) of the agent;
    - (*mandatory*) ```MomentOfInertia``` (type ```double```) is the moment of inertia (in {math}`\rm kg\,m^2`) of the agent, with respect to a vertical axis going through the center of mass of the agent;
    - (*mandatory*) `FloorDamping` is the translational relaxation rate in inverse seconds.
    - (*mandatory*) `AngularDamping` is the angular relaxation rate in inverse seconds. Both rates must be supplied and nonzero. Use positive rates for dissipative motion.
  - The pedestrian tests use five `Shape` elements ordered from left to right shoulder. The engine reads the shapes in file order and infers the reference orientation from the first and last centres. It numbers the disks locally from zero and ignores any `Shape` attribute named `Id`.
    - (*optional*, *unused*) ```Type``` is unused for now since the current version only handles disks, but we mention it since we are working on adapting the model to other active modes.
    - (*mandatory*) ```Radius``` (type ```double```) is the radius of the disk;
    - (*mandatory*) `MaterialId` must identify a material declared in the [materials file](#materials).
    - (*mandatory*) ```Position``` (type ```std::pair<double>```) is the position of the center of mass of the shape, <span style="color: red">relative to the center of mass of the agent</span>.

## Dynamic information
### Agent Dynamics
#### As input
```xml
<?xml version="1.0" encoding="utf-8"?>
<Agents>
    <Agent Id="0">
        <Kinematics Position="1.115,0.362" Velocity="0.00,0.00" Theta="-0.29" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
    <Agent Id="1">
        <Kinematics Position="0.211,0.235" Velocity="0.00,0.00" Theta="-0.48" Omega="0.00"/>
        <Dynamics Fp="100.0,0.00" Mp="0.00"/>
    </Agent>
    <Agent Id="2">
        <Kinematics Position="0.239,0.920" Velocity="0.00,0.00" Theta="-0.16" Omega="0.00"/>
        <Dynamics Fp="100.0,0.00" Mp="0.00"/>
    </Agent>
    <Agent Id="3">
        <Kinematics Position="0.724,0.929" Velocity="0.00,0.00" Theta="0.35" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
    <Agent Id="4">
        <Kinematics Position="0.463,0.252" Velocity="0.00,0.00" Theta="-0.21" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
    <Agent Id="5">
        <Kinematics Position="0.437,0.709" Velocity="0.00,0.00" Theta="-0.36" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
    <Agent Id="6">
        <Kinematics Position="0.757,0.299" Velocity="0.00,0.00" Theta="-0.20" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
    <Agent Id="7">
        <Kinematics Position="1.039,0.875" Velocity="0.00,0.00" Theta="-0.07" Omega="0.00"/>
        <Dynamics Fp="100.0,0.0" Mp="0.00"/>
    </Agent>
</Agents>
```
- (*mandatory*) ```<Agents>``` and its closing tag ```</Agents>``` enclose all data.
  - (*mandatory*) ```<Agent>``` and its closing tag ```</Agent>``` enclose each agent. It contains the ```Id``` of the agent, which should be in the [Agents file](#agents):
    - (*mandatory*) The ```<Kinematics>``` tag is the current state of the agent, and contains the following fields:
      - (*mandatory*) ```Position``` (type ```std::pair<double>```) is the position of the center of mass of the agent;
      - (*mandatory*) ```Velocity``` (type ```std::pair<double>```) is the velocity of the center of mass of the agent;
      - (*mandatory*) ```Theta``` (type ```double```) is the angle between the direction of the body, ie the line of sight when looking straight, and the x-axis.
      - (*mandatory*) ```Omega``` (type ```double```) is the angular speed of the body.
    - (*mandatory*) The ```<Dynamics>``` tag is the driving forces given to the agent, and contains the following fields:
      - (*mandatory*) ```Fp``` (type ```std::pair<double>```) is the driving force;
      - (*mandatory*) ```Mp``` (type ```double```) is the driving torque;

Positive angles are counterclockwise. The input drive `Fp` is a force in N and `Mp` is a torque in N m. With mass {math}`m`, moment of inertia {math}`I` and damping rates {math}`\lambda,\lambda_r`, free motion obeys

```{math}
\dot{\mathbf v} = \frac{\mathbf F_p}{m}-\lambda\mathbf v,
\qquad
\dot{\omega} = \frac{M_p}{I}-\lambda_r\omega.
```

For constant loads the targets are {math}`\mathbf v_{\rm des}=\mathbf F_p/(m\lambda)` and {math}`\omega_{\rm des}=M_p/(I\lambda_r)`. For a mechanically inactive agent the engine integrates the exponential relaxation over the interval to obtain position and angle.

#### As output
After one call the output contains `Kinematics` only. Restore each agent's `Dynamics` by ID before the next call. The example below rounds the output for display.

```xml
<?xml version="1.0" encoding="utf-8"?>
<Agents>
    <Agent Id="0">
        <Kinematics Position="1.12016,0.362" Velocity="0.0999059,0" Theta="-0.29" Omega="0"/>
    </Agent>
    <Agent Id="1">
        <Kinematics Position="0.217882,0.235" Velocity="0.133208,0" Theta="-0.48" Omega="0"/>
    </Agent>
    <Agent Id="2">
        <Kinematics Position="0.245295,0.92" Velocity="0.121837,0" Theta="-0.16" Omega="0"/>
    </Agent>
    <Agent Id="3">
        <Kinematics Position="0.728048,0.929" Velocity="0.0783562,0" Theta="0.35" Omega="0"/>
    </Agent>
    <Agent Id="4">
        <Kinematics Position="0.468136,0.252" Velocity="0.0994128,0" Theta="-0.21" Omega="0"/>
    </Agent>
    <Agent Id="5">
        <Kinematics Position="0.442349,0.709" Velocity="0.103535,0" Theta="-0.36" Omega="0"/>
    </Agent>
    <Agent Id="6">
        <Kinematics Position="0.761916,0.299" Velocity="0.0951545,0" Theta="-0.2" Omega="0"/>
    </Agent>
    <Agent Id="7">
        <Kinematics Position="1.04374,0.875" Velocity="0.0916612,0" Theta="-0.07" Omega="0"/>
    </Agent>
</Agents>
```

### Agent Interactions
The eight-agent example above has no loaded contact after the first call. The following examples come from the isolated tests in `tests/mechanical_layer/test_restart/test.py`. The engine writes `AgentInteractions.xml` while contacts carry positive normal load and removes it after the last contact is released.

The agent pair in `test_normal_contact` carries a purely normal load. A zero tangential displacement is written explicitly so the next call can read the contact.

```xml
<Interactions>
    <Agent Id="0">
        <Agent Id="1">
            <Interaction ParentShape="2" ChildShape="2" TangentialRelativeDisplacement="0,0" Fn="-280.86590467109642,0" Ft="-0,-0" />
        </Agent>
    </Agent>
</Interactions>
```

The wall case in `test_saved_spring_after_sliding` reaches the Coulomb limit. The tangential displacement is the spring state **after** the friction correction.

```xml
<Interactions>
    <Agent Id="0">
        <Wall ShapeId="2" WallId="0" CornerId="1" TangentialRelativeDisplacement="-0,2.3728986885404998e-07" Fn="-561.9178388093228,0" Ft="-0,-0.56191783880932278" />
    </Agent>
</Interactions>
```

* Each contacting disk pair appears once. The outer and inner `Agent` elements identify the parent and child by their input IDs. Their order follows the active agents internally. Do not assume that the parent has the smaller external ID.
* `ParentShape` and `ChildShape` are zero-based disk indices within the corresponding agents. Multiple disk pairs can belong to the same two agents.
* For a wall, `ShapeId` is the parent's disk index. `WallId` is the zero-based position of the wall in the geometry file. `CornerId` selects the segment joining corners `CornerId` and `CornerId + 1`.
* Each contact carries three two-component vectors in world coordinates. `TangentialRelativeDisplacement` is in metres. `Fn` and `Ft` are the normal and tangential forces on the parent in newtons. Reverse their signs for the reaction on the child.
