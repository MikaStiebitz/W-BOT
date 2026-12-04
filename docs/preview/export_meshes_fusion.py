"""Exports the gondola (50_Gondel_V2) from the open Fusion design as triangle meshes in world
coordinates (mm): the input of scene.html. Run inside Fusion (Scripts and Add-Ins) with
V-Shape-Plotter open, then copy the file to v1.0/cad/montage_export/ and name it after the
Fusion version (meshes_v39_gondola.json = version 39). The design is only read."""
import json
import os

import adsk.core
import adsk.fusion

OUT = os.path.join(os.path.expanduser("~"), "Documents", "wbot-preview-export", "meshes_gondola.json")


def run(_context: str):
    app = adsk.core.Application.get()
    root = adsk.fusion.Design.cast(app.activeProduct).rootComponent
    out = []

    def grab(occ):
        for b in occ.bRepBodies:
            calc = b.meshManager.createMeshCalculator()
            calc.setQuality(adsk.fusion.TriangleMeshQualityOptions.NormalQualityTriangleMesh)
            m = calc.calculate()
            out.append({
                "occ": occ.fullPathName, "body": b.name, "vis": bool(b.isVisible),
                "ap": b.appearance.name if b.appearance else None,
                "pos": [round(c * 10.0, 2) for c in m.nodeCoordinatesAsDouble],      # cm -> mm
                "nrm": [round(c, 3) for c in m.normalVectorsAsDouble],
                "idx": list(m.nodeIndices),
            })
        for child in occ.childOccurrences:
            grab(child)

    grab(root.occurrences.itemByName("50_Gondel_V2:1"))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(len(out), "bodies ->", OUT)
