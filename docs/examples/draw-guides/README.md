# Draw panel tooltips and circle diameter

The pictures below come from the ribbon's canvas renderer at 2× scale. Green numbers give the pick order. Red shows the result. Grey shows the existing objects and measurements. The boxed number in TTR is a radius entered at the keyboard.

| LINE · Отрезок | PLINE · Полилиния |
| --- | --- |
| ![Separate lines](LINE.png) | ![Line, arc and line in one polyline](PLINE.png) |
| **Center, Radius · Центр, радиус** | **Center, Diameter · Центр, диаметр** |
| ![Pick a radius](CIRCLE.png) | ![Measure the full diameter from the center](CIRCLE_CD.png) |
| **2-Point · 2 точки** | **3-Point · 3 точки** |
| ![Opposite ends of the diameter](CIRCLE_2P.png) | ![Three points on the circle](CIRCLE_3P.png) |
| **Tangent, Tangent, Radius · 2 точки касания, радиус** | **Three tangents · 3 точки касания** |
| ![Pick two objects and enter a radius](CIRCLE_TTR.png) | ![Pick all three sides of the triangle](CIRCLE_TTT.png) |

## Reproduce the diameter error

Start `CIRCLE`, enter `400,210`, choose `D` and pick `440,240`. The two points are 50 units apart. AutoCAD 2024 produces a circle centered at the first point with radius 25. On OCS `57c855db44` the radius is 50. Entering the number `50` instead gives the correct radius even on the original build. Repeat using `CIRCLE_CD` and omit the `D` step.

## Check the results

[AutoCAD input](autocad-input.txt) contains the original commands for a disposable drawing in the world XY plane. Keep blank lines and double spaces when saving as an SCR file. Use zero polyline width and disable running object snaps. The two circles at the top use tangent selections. The last one uses three deferred tangent snaps.

[Reference data](reference.json) lists only the 20 test entities, in creation order within each type. Lines store two XYZ points. Polylines store the closed flag followed by X, Y and bulge for each vertex. Circles store center XYZ and radius. These numbers come from the AutoCAD 2024 drawing exported to DXF through OCS.

Run from the repository root with Python 3.9+ and `ezdxf` installed. Use the actual path of the editor executable on your system.

```sh
python docs/examples/draw-guides/check_draw.py /path/to/OpenCADStudio
cargo test --locked -p ocs_commands --lib modules::draw::draw::circle::tests
cargo test --locked -p ocs_ui --lib ui::ribbon::preview::
```

The Python check uses `--serve` in a temporary profile. It compares 10 lines, two polylines and six circles in four runs. It combines point events and typed coordinates with CIRCLE options and direct commands. It checks Undo, Close, continuing a line with Enter and a tangent arc inside an open polyline. A difference above 1e-7 drawing units or a count mismatch fails the run.

The two remaining circles require object picks. The Rust test `tangent_methods_choose_the_circle_near_the_picked_contacts` exercises the native TTR and TTT handlers with the same lines and picks. The expected centers are (70, 330) and (280, 330), both with radius 30. The diameter test also checks the live preview, dynamic field scale, zero-length rejection, default on Enter and numeric input.
