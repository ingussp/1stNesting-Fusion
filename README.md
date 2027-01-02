# 1stNesting for Autodesk Fusion

Autodesk Fusion add-in **v1.02** for Windows, based on the [1st Nesting FreeCAD workbench](https://github.com/ingussp/1st-Nesting-Freecad).

## Versioning

The root commit `First light` is version 1.00. Each subsequent commit increases the Fusion version by 0.01. For a new clone, copy `tools/version_hook.py` to `.git/hooks/pre-commit` and make it executable to enable automatic updates. The hook requires Python 3 and updates the add-in manifest, this guide and the test package description.

## Current functionality

- HTML control panel with parts, materials, nesting and results tabs.
- Recursive collection of bodies from selected components and their children, retaining separate assembly instances and avoiding duplicates within overlapping selections.
- Opening a closed panel automatically adds the current Fusion tree selection, including bodies inside selected parent components.
- Automatic `1stNesting_Preview` Fusion document with real BRep copies, square perimeters and translated captions for parts without/with texture direction. Quantities, texture, angles, removal and rotations update the preview. Texture parts move to the lower group with parallel arrows.
- The two largest planar faces determine the displayed side: prefer more inner contours, then the smaller face area to account for edge milling. Machining faces upward; exact bores and pockets remain in the copies. Fusion's projected outline handles edge-milled footprints which extend beyond a single planar face.
- Select/deselect all and Remove selected are repeated below the parts table when it contains more than five rows.
- Bidirectional selection between the parts table and the owned Fusion preview, including face/edge picks, tree branches, 2D curves and multiple selected parts.
- Planar solid snapshots, closed sketch profiles, thickness checks, quantities, rotations and texture direction.
- Rectangular stock with explicit width (X) / height (Y) labels, and multi-profile DXF/SVG part import. Closed contours are grouped by containment. Direct inner loops are holes and nested material islands become separate parts. Coincident copies are skipped. Open contours are rejected.
- Direct DXF stock import into the plugin, without opening a Fusion document. An offcut editor supports selectable hole exclusions, texture direction, four longest edge dimensions, zoom and pan. The material preview shows the chosen holes and grain arrow.
- Windows x64 CLI-nesting integration, fast and continuous calculation, cancellation, result previews, reconstructed solids and SVG reports.
- Run Nesting remains clickable and explains missing active parts/material. Mixed thicknesses require confirmation before calculation.
- Top-view CAD DXF export from the active result or the latest calculation. Includes joined bridges, exact sketch curves and visible panel machining.
- Manual cutting bridges with sheet selection, full-width collision checks, joined solids and planar profiles. The result remains editable after reopening a local F3D archive.
- Open **Settings → Language** to search the 50 FreeCAD languages by English name, native name or code. Selecting a language applies it immediately. Other settings are applied when you click **Save**.
- Edit quantity and rotation count directly in each part row.
- Every reopening starts with empty parts, stock and results. The language and the last rectangular sheet width, height and quantity are retained.

Disconnected projected silhouettes remain unsupported.

## CLI-nesting on Windows x64

Open **Settings** using the gear icon to see the selected executable's version, source and full path. Once installed, the engine works offline. Opening the panel or running a job does not contact a release server.

- Choose **GitHub** to check the [CLI-nesting release](https://github.com/ingussp/CLI-nesting/releases/latest). Confirm with **Yes** to install. The add-in verifies SHA-256 and tests the binary before replacing the copy in `1stNesting/data/engines/github/`.
- For manual installation place the trusted Windows x64 `clinesting.exe` beside `1stNesting.py`. Download [the Windows x64 archive](https://github.com/ingussp/CLI-nesting/releases/latest/download/clinesting-windows-x86_64.tar.gz) and extract it first.
- An existing `python -m pip install clinesting` can also supply the engine. Fusion checks the package's `binary_path()` when importable and checks standard Windows Python user, local and registered installation directories. Settings only offers updates from GitHub.

Before each nesting run and GPU query, the add-in compares numeric components of each available executable's `--version` output. It skips failed probes and uses the newest working version. In a tie, priority is manual, GitHub, installer (bundle), then pip. PyPI package numbers and executable versions may differ. The job's `session.json` records the exact executable used.

## Install and run on Windows

The [Windows installer](https://1nesting.com/fusion360/) downloads the add-in and the latest CLI-nesting release separately from GitHub. It places the engine in `1stNesting/clinesting/windows-x86_64/`. The source ZIP contains only the add-in and project files.

For a manual installation:

1. Extract the repository ZIP into a permanent writable folder. Extract [CLI-nesting for Windows x64](https://github.com/ingussp/CLI-nesting/releases/latest/download/clinesting-windows-x86_64.tar.gz) and copy `clinesting.exe` next to `1stNesting/1stNesting.py`.
2. Open Fusion and **Utilities → Add-Ins → Scripts and Add-Ins** (`Shift+S`).
3. Choose **+ → Script or add-in from device** and select this repository's **`1stNesting`** folder.
4. Run **1stNesting**, version **1.02**. The Utilities toolbar contains the nesting command and settings.

Automatic startup registers the toolbar commands without opening the panel while Fusion is still initializing. Click the nesting command when you want to begin. Running the add-in manually from Scripts and Add-Ins opens the panel immediately.

Keep the folder, entry file `1stNesting.py` and manifest `1stNesting.manifest` named consistently. Fusion uses these names to identify the add-in. Python's `adsk` modules are supplied by Fusion; they are not installed with pip.

Select a body, planar face, closed sketch profile or parent component in Fusion, then choose **Add Selected**. Add material, configure the layout and run nesting. Closing and reopening the panel starts a new job. Runtime files are created under `1stNesting/data/` and are excluded from Git.

If the panel is closed, select components or bodies in the Fusion browser before opening it; they are added to the new session automatically. Reopening does not restore the previous job.

Adding parts opens the preview document. Each row with a positive **Qty** appears once. Changing a positive quantity preserves the view and selection. Zero hides the row from the preview and excludes it from nesting. A matched group appears once with all its members. **Run Nesting** uses the full quantities from the table. Parts without texture occupy the upper red square; choosing X or Y moves their copies into the lower blue square. Y and enabled custom angles rotate copies so their grain arrows point along +X, matching the nesting input. Returning to **—** moves them back. The preview uses fast height-sorted shelf packing derived from the FreeCAD workflow; it is a preparation view and does not replace the production nesting calculation. Original documents remain unchanged. The add-in reuses its preview document, replaces only its own generated content and recreates the document if it was closed. New sessions clear old preview copies.

Click a part row to highlight it in the preview. Ctrl-click rows to add or remove them, or use the checkboxes. Selecting parts in the Fusion preview highlights and checks the corresponding table rows, including Fusion's Ctrl multi-selection. A picked face or edge selects the same row as its body. Clicking empty preview space clears the table selection. The first selected row scrolls into view without rebuilding the table or disturbing edits. Selections in original model documents do not change the table. Geometry edits retain selection for the rows that still exist.

### Set custom angle

Choose **X** or **Y** for texture direction and check **Custom angle** on each part or matched group to edit. Click **Set custom angle**. Row selection does not affect this command. The first eligible checked row supplies the starting value and dial silhouette. Drag the dial through 360°, use the mouse wheel or arrow keys, or type a value (including fractional degrees). The dial turns counterclockwise from the selected texture axis. Positive values now describe the direction of the arrow, so the part turns in the opposite direction when aligning it with the sheet.

The red arrows with black outlines rotate on all copies of the checked parts in the Fusion preview. Each arrow moves relative to its own saved angle. Cancel or Escape restores the original arrows. Save applies the common angle and repacks the preview with horizontal grain, retaining the 0°/180° nesting restriction.

### Nesting settings

**Sheet & Offcut Materials** contains the hole-to-part clearance. Select a material and choose **Edit** to adjust the same clearance while marking sheet holes. Save applies the selected holes and shared clearance together. Cancel discards the dialog changes. In **same as part spacing** mode the disabled field shows the current part spacing in the selected units. **Run Nesting** places **Sheet settings** (units, sheet margin and part spacing), **Search mode** (including fill direction) and **CPU/GPU settings** side by side. Narrow to wide and Wide to narrow are available in both search modes and leave texture alignment unchanged. Show GPUs scans in the background. Close or cancel the dialog to stop the scan.

Preferences survive reopening the tool, including explicit unit changes, spacing, clearance, direction, time limits, CPU/GPU choices and tolerances. The initial units follow the active design until edited. Every new session starts with empty parts, stock and results, apart from any current Fusion selection.

### Mark selected part holes

Select one part and choose **Mark selected part holes**. Click an opening or use its checkbox. Green openings are available for nesting. Zoom with the wheel, drag to pan and use **Fit all** to reset the view. Save to apply the choice to all copies of that row. Reopen the editor to change or clear the selection.

The preview shows machining details, including blind pockets. For solids the editor only offers openings visible through the entire projected body. A counterbore offers the narrower through opening. If Fusion cannot verify an opening, it remains reserved. Mark holes before grouping parts with **Match texture**. After a physical X/Y flip, review and mark the new projection again.

The engine receives the outer polygon in `points` and only the marked polygons in `holes` in the same coordinate system. Part openings allow placement. The shared hole-to-part clearance sets the gap between each marked stock hole and the surrounding parts.

### Match texture

Select at least two rows with equal quantities and choose **Match texture**. Drag the outlines into the desired relative positions. Edges and centres snap into alignment. The editor checks the configured spacing, including during dragging. Click an outline or a name and use **Rotate** to turn that part clockwise by 90°. Zoom with the wheel and pan with the middle button or by dragging empty space.

Save to create one active group row. Set its quantity or grain direction there. With X or Y grain the engine tries 0° and 180° after aligning the grain horizontally. Select the group to reopen the editor. Select additional rows of equal quantity to extend it. Remove the match in the editor to restore separate parts. **Remove selected** in the main table deletes the group and its members.

The preview and result show the original individual parts. The engine reserves a connected outline for the group. Occupied area excludes connectors and through holes. The green outline shows the single reusable offcut when one is reported by the engine.

### Cutting bridges

1. After nesting, choose **Create bridges** in **Result info**. The same command next to **Match texture** in **Parts** opens an active saved result, or the latest calculation if no result document is active.
2. Select a sheet and set the bridge width. The default is 1 mm. The panel follows the current mm/inch setting. Use the wheel to zoom around the pointer and drag with the left or middle mouse button to pan.
3. Click near the first outer edge, then a different part's outer edge. The orange preview covers the strip's entire width. A red line signals an invalid attachment. Right-click or choose **Cancel first point** to start over.
4. Select rows to highlight bridges. Use Ctrl or Shift for multiple rows and **Delete selected** or the Delete key to remove them. Select **OK** to create a separate **Nesting_Bridges** document.

Each connected 3D group is fused into one solid. Connectors span the common height of the adjacent parts. Planar and mixed groups become a single planar face with its holes. Unconnected parts remain independent. The stock boundary is a separate sketch. Use the joined bodies for CAM.

Save a new **Nesting_Result** or **Nesting_Bridges** document to retain the original shapes and sheet coordinates. Open it, activate its tab, and choose **Parts → Create bridges** to edit a copy. Removing the last bridge restores the original parts. Older results created before this editor lack the embedded geometry and need to be regenerated.

### CAD DXF export

Choose **Result info → Export to DXF** and select a destination. The active Fusion nesting document takes priority, including saved F3D results and joined bridges. Activate the **Nesting_Bridges** tab to include its connectors. The export button is available even in a fresh session. With a source or preview tab active, the command uses the latest calculated placements and frozen CAD shapes. Open the desired result first to include changes made in its tab.

The DXF uses the units selected in the panel at export time. An inch-based Fusion design starts the panel in inches. Switch between **mm** and **in** without rerunning nesting. Both the export button and the save dialog identify the units. Coordinates and radii are converted together with the drawing's unit declaration. The DXF contains all placed parts and uses one layer per part or joined network. Sheet numbers are included in layer names. Sheet borders, labels, reusable-offcut graphics and hidden bottom machining are excluded. The export is a 2D top view with no machining depths. The writer emits LINE, ARC, CIRCLE and SPLINE entities. It replaces the destination only after all geometry has been processed.

The projection supports sheet parts with planar faces, vertical walls and axial bores. Complex curved faces and overlapping projections that cannot be verified may prevent export. Mixed solid/profile bridge networks are planar and retain through holes only. Older saved polygonal sketches retain their existing accuracy. Re-add the original profiles to preserve exact curves in new results. Archives without embedded result data require a new calculation.

### DXF offcuts

**Add** remembers the last successfully added rectangular dimensions and quantity in millimetres, including across sessions. A duplicate increases the row quantity and keeps the entered count for the next addition. Choosing texture Y rotates the preview and engine input 90° clockwise around a shared origin for the boundary and all holes. The fields retain the original dimensions.

For an offcut, choose **Materials → Add DXF offcut**, select its row, then **Edit** (or double-click the row). Click an inner contour or its checkbox to reserve that hole, choose texture **X**, **Y** or **—**, then save. Selected holes are hatched and excluded from nesting. Inner contours start unselected, following the FreeCAD workflow. The four longest outer edges show their actual lengths in the chosen units. Drag to pan, use the wheel or +/− to zoom, and **Fit all** to reset the view. Cancel leaves the material unchanged.

**Run Nesting** always responds to a click: missing active parts or material opens an error dialog, and different thicknesses open a confirmation warning. A running job cannot be started twice. In Results, **Show result in a separate tab** creates the Fusion result document. Its solids and 2D report holes share one rigid XY transform fitted to the engine's published contours. Prepared top/bottom orientation is retained; result reconstruction only rotates around Z. Sheets appear side by side with a 50 mm gap.

Before export to the engine, Y-grain sheets rotate −90° so the grain is horizontal; Y-grain parts and enabled custom angles receive the same normalization used by the preparation preview. Grain-enabled parts allow only **0° / 180°**, also displayed in their read-only rotation fields. Removing grain restores the stored free-rotation setting. Results with rotations outside the job's allowed angles are rejected.

The direct stock reader supports planar ASCII DXF lines, circles, arcs, ellipses and 2D polylines (including bulges), and converts drawing units to millimetres. A stock file must contain one closed outer contour and disjoint inner contours. Binary DXF, splines, block inserts, open contours and ambiguous nested islands are rejected; convert these to supported planar contours before importing.

## Result checks

When a run finishes, a small dialog reports the duration in minutes and seconds. Runs shorter than a second show `< 00:01`. Partial placements are identified separately. **Result info** lists the placed parts on the selected sheet in four columns, with each part's color and rotation.

A matched group has a green outline and one shared direction arrow when grain is enabled. Part hole marks follow a rigid turn by matching projected contours. If the projection changes or the match is ambiguous the turn is rejected. Clear the marks before rotating onto another face, then mark the new openings.

In the separate result tab, use the browser eye icons to show or hide parts, sheet boundaries, the green single-piece offcut and the result summary independently. Newly imported DXF stock keeps its original lines, circles, arcs and ellipses for the CAD sketch. The nesting engine uses sampled contours and only the selected stock openings.

Unplaced parts share a red square frame with a heading above it, as in the preview. Each source appears once with its quantity in the browser. Selecting a sample selects its source row or texture group. Select the corresponding row while the result tab is active to highlight the sample. These examples are excluded from DXF and bridge operations.

Choose **Settings → Sheet area** to display areas in m² (default, three decimal places) or mm² (rounded to whole numbers). This applies to the result panel, newly opened result tabs and SVG reports, independently of length units. It does not change percentages or the underlying geometry.

Occupied area subtracts only marked openings. Net area subtracts every physical through-hole. Both percentages use the area of sheets with placements, excluding selected stock openings. Waste is the complement of occupied utilisation on used sheets. The largest reusable offcut is displayed independently.

## SVG report

Choose **Export SVG** after running nesting. Open the saved SVG directly in a browser to highlight all copies of a part on a sheet by pointing at a drawing or list row, or press Tab to focus each group. Hover over one copy for its placement X, Y, rotation and net area. Each group refers to one source row. Part dimensions use the original outline and include thickness when available. Small pieces keep their color and tooltip when a number would cover an opening or extend outside the part.

The diagram uses the engine's sheet orientation. Green hatching marks the single reusable offcut. Unplaced parts are listed separately. The report uses the language and display units selected at export, with original geometry in millimetres. It includes a timestamp, completion status, sheet counts, waste, occupied and net areas, and machine-readable JSON metadata. Browser printing fits the whole report to one A4 page. Use the SVG zoom controls in your viewer for detailed inspection of long jobs.

## Development and validation

Python unit tests use the standard library. For integration tests, extract the latest Windows x64 CLI-nesting release and place the executable in `1stNesting/clinesting/windows-x86_64/clinesting.exe` before running the suite. This local file is ignored by Git.

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Optional Windows network test with GitHub updates and real nesting jobs in a temporary directory. Run `python -I tests/live_engines.py` with the Python interpreter shipped with Fusion or a Windows Python.

GUI checks require Node.js, Playwright and an installed Google Chrome browser:

```powershell
npm install --ignore-scripts
npm run test:gui
npm run test:languages
```

The language check covers all 50 catalogs, four tabs, nine dialogs and accessibility text. GUI tests also cover stock editing, SVG/checkbox hole selection, texture arrows, edge dimensions, zoom/pan, cancel/save, units, selection toggling and a narrow panel. Python tests cover DXF parsing, document-free stock import, selected stock holes in real CLI placements, component traversal, initial selection and fresh-session behavior. `tests/FusionIntegrationTest/` contains an optional native Fusion integration script; run it through Fusion's Scripts and Add-Ins dialog. It creates temporary unsaved test documents and writes its report locally.

`tests/FusionPreviewTest/` adds native checks for blind bores on opposite faces, upright panels, retained solid volume, square frames, grain/quantity changes, document reuse, empty sessions and reopening a closed preview. Its report is written to the ignored `tests/native-data/PREVIEW_RESULTS.json`. Pure Python tests also check square packing, non-overlap, caption spacing and all 50 translated perimeter headings; `tests/parts_actions.cjs` covers the five/six-row toolbar threshold.

Selection regression tests cover Fusion assembly proxies, faces/edges, nested groups, 2D profiles, quantity changes, source-document isolation and rebuilding selected parts. `tests/selection_sync.cjs` covers row/Ctrl/checkbox interactions, native multi-selection packets, no feedback loop, stale-session rejection, clearing and editing fields without changing selection. The native preview script also exercises real Fusion selection APIs.

`tests/run_validation.cjs` covers the always-active button, missing/zero-quantity parts, missing sheets, thickness confirmation and duplicate-run protection. `tests/test_placement.py` covers arbitrary preparation/placement rotations, the 180° rotation-origin regression, matching report holes, sheet offsets and grain constraints. `tests/check_result_job.py JOB_FOLDER` audits a local job's rigid transforms, sheet containment and polygon overlap. For an optional native audit of that same job, put its absolute folder path in the ignored `tests/native-data/result-job-path.txt`, then run FusionPreviewTest. It reconstructs all solids and checks contour bounds, volume, upper-face signatures, sheet bounds and exact BRep intersections; user geometry and reports stay local.

Rebuild the bundled language data or command icons with:

```powershell
python tools/build_translations.py
python tools/build_icons.py
```

Source catalogs remain in `1stNesting/ui/lng/`; Fusion aliases are generated into `lng/fusion/` and the browser bundle `ui/catalogs.js`. [TRANSLATIONS_SOURCE.json](TRANSLATIONS_SOURCE.json) records the exact upstream commit and checksums. Native Fusion smoke checks have covered add-in registration, recursive selection of the cabinet's parent component, language changes and closing/reopening after adding material. See [LOCAL_CHANGES.md](LOCAL_CHANGES.md) for the local development history.

For an isolated native dial test, create the empty file `tests/native-data/angle-only` before running FusionPreviewTest. The script uses a temporary design, writes `ANGLE_RESULTS.json` and `angle-live.png` in the same directory and returns to the previous design. Remove the marker to resume the full suite.

The Fusion-only separate-tab action has explicit translations for all 50 languages in `tools/fusion_labels.json`; rebuilding the catalogs retains those labels.

## Licensing

Original work retains the [MIT license](LICENSE). The separately downloaded engine and dependencies retain their separate terms and notices; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `1stNesting/clinesting/windows-x86_64/licenses/`.
