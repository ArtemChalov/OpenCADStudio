# ARC construction examples

These files accompany the proposed ribbon tooltips and live guides. Only the two preceding code commits are needed by the editor.

## Visual checks

With ribbon previews enabled, hover over the 11 entries in **Home → Draw → Arc**. Compare the pick order for Start, Center, Angle with Center, Start, Angle. Turn previews off and check that the text remains.

![Numbered picks, typed values and arc direction](arc-tooltips.png)

For the next two checks start a blank drawing in World UCS with dynamic input on, angles in decimal degrees, and object snaps off. Use the coordinates below as absolute positions. The panels illustrate the expected feedback before the final click.

![Tangent direction from the start and Ortho-constrained chord](arc-phantoms.png)

1. **Start, End, Direction**. Turn Ortho off. Pick (100, 100), then (40, 100). Move to (80, 160). The dashed ray starts at the first pick. Its angle from +X is about 108.435°. Repeat via `ARC` → End → Direction.
2. **Continue**. Finish a line from (−80, 0) to (0, 0). Turn Ortho on and start `ARC_CONT`. Move to (−5, 60). The endpoint projects to (0, 60). The dashed chord and its dimension read 60 at 90°. The preview is a semicircle of radius 30. Repeat via `ARC` and Enter at the first prompt.
3. Move the pointer with Ortho on and off, accept one arc and cancel another. The temporary lines and dimensions should disappear in both cases. Continue again from the last accepted endpoint.

## Geometry checks

Open [arc-comparison.dxf](arc-comparison.dxf) and switch between the cyan **OCS** layer and the red **AutoCAD** layer (initially off). They contain the same 17 test arcs in 16 cells. Cell 11 continues a line with an arc and then continues that arc. The last row includes negative inputs. The drawing contains the finished geometry. Check live guides during construction.

[check_arcs.py](check_arcs.py) lists the inputs and replays them in a separate `--serve` process with temporary settings and drawing files. It needs Python 3 and `ezdxf`. Run it from this directory, supplying the path to the editor you want to check.

```sh
python check_arcs.py /path/to/OpenCADStudio
```

The script runs the general `ARC` command and the dedicated `ARC_*` commands with both point input and typed coordinates. Each of the 68 comparisons samples 101 points along the exported arc and the AutoCAD 2024 reference. It allows reversed storage order and reports a failure when the maximum separation exceeds 1e-7 drawing units. This checks geometry. The two visual checks above cover the overlay.
