import typer
from pathlib import Path
from loguru import logger
from biv_lite import BivMesh
import numpy as np
from biv_lite.biv_mesh import SURFACE_START_END
import plotly.graph_objs as go
from plotly.offline import plot
import functools
from biv_lite.meshing.GPDataSet import GPDataSet
from biv_lite.meshing.biv_enums import Surface, ContourType


CONTOUR_COLORS = {
    ContourType.TRICUSPID_PHANTOM: "rgb(186,85,211)",
    ContourType.LAX_RA: "rgb(0,0,205)",
    ContourType.SAX_RV_FREEWALL: "rgb(65,105,225)",
    ContourType.LAX_RV_FREEWALL: "rgb(139,0,139)",
    ContourType.SAX_RV_SEPTUM: "rgb(153,50,204)",
    ContourType.LAX_RV_SEPTUM: "rgb(0,191,255)",
    ContourType.SAX_RV_EPICARDIAL: "rgb(30,144,255)",
    ContourType.LAX_RV_EPICARDIAL: "rgb(0,0,205)",
    ContourType.LAX_RV_ENDOCARDIAL: "rgb(65,105,225)",
    ContourType.SAX_RV_ENDOCARDIAL: "rgb(0,206,209)",
    ContourType.SAX_RV_OUTLET: "rgb(72,209,204)",
    ContourType.OUTLET_RV_FREEWALL: "rgb(32,178,170)",
    ContourType.OUTLET_RV_SEPTUM: "rgb(95,158,160)",
    ContourType.OUTLET_RV_EPICARDIAL: "rgb(95,158,160)",
    ContourType.PULMONARY_PHANTOM: "rgb(128,0,0)",
    ContourType.MITRAL_PHANTOM: "rgb(0,255,0)",
    ContourType.AORTA_PHANTOM: "rgb(205,92,92)",
    ContourType.LAX_LA: "rgb(220,20,60)",
    ContourType.SAX_LV_EPICARDIAL: "rgb(255,127,80)",
    ContourType.LAX_LV_EPICARDIAL: "rgb(85,107,47)",
    ContourType.SAX_LV_ENDOCARDIAL: "rgb(50,205,50)",
    ContourType.LAX_LV_ENDOCARDIAL: "rgb(128,128,128)",
    ContourType.EXCLUDED: "rgb(246,132,9)",
    ContourType.SAX_LA: "rgb(132,114,0)",
    ContourType.SAX_RA: "rgb(114,246,255)",
    ContourType.SAX_LAA: "rgb(158,193,255)",
    ContourType.SAX_LPV: "rgb(114,97,123)",
    ContourType.SAX_RPV: "rgb(158,0,0)",
    ContourType.SAX_SVC: "rgb(0,79,255)",
    ContourType.RV_INSERT: "rgb(255,20,147)",
    ContourType.APEX_POINT: "rgb(0,191,255)",
    ContourType.MITRAL_VALVE: "rgb(255,0,0)",
    ContourType.TRICUSPID_VALVE: "rgb(128,0,128)",
    ContourType.AORTA_VALVE: "rgb(0,255,0)",
    ContourType.PULMONARY_VALVE: "rgb(0,43,0)",
    ContourType.LAX_LV_EXTENT: "rgb(0,0,205)",
    ContourType.LAX_LA_EXTENT: "rgb(0,205,205)"
}

POINTS = [
    ContourType.TRICUSPID_VALVE, ContourType.MITRAL_VALVE, ContourType.AORTA_VALVE,
    ContourType.PULMONARY_VALVE, ContourType.APEX_POINT, ContourType.RV_INSERT
]


def plotly_surface(
    biv: BivMesh,
    face_color_lv: str="rgb(0,127,0)",
    face_color_rv : str="rgb(0,127,127)", 
    face_color_epi : str="rgb(127,0,0)"
) -> list:
    """Plot surface using plotly."""

    # get the vertices
    x, y, z = biv.nodes.T

    surface_props = [
        {
            "surface": Surface.LV_ENDOCARDIAL,
            "color": face_color_lv,
            "name": "LV endocardium",
            "opacity": 1
        },{
            "surface": Surface.RV_FREEWALL,
            "color": face_color_rv,
            "name": "RV free wall",
            "opacity": 1
        },{
            "surface": Surface.RV_SEPTUM,
            "color": face_color_rv,
            "name": "RV septum",
            "opacity": 1
        },{
            "surface": Surface.EPICARDIAL,
            "color": face_color_epi,
            "name": "Epicardium",
            "opacity": 0.4
        }
    ]

    # create graphic objects
    output = []
    for surface_type in surface_props:
        surface_index = SURFACE_START_END[surface_type['surface']]

        # surface mesh
        ijk = [np.asarray(biv.elements[surface_index[0]: surface_index[1] + 1, idx]) for idx in range(0,3)]
        triangles = go.Mesh3d(
            x=x,
            y=y,
            z=z,
            color=surface_type["color"],
            i=ijk[0],
            j=ijk[1],
            k=ijk[2],
            opacity=surface_type["opacity"],
            name=surface_type["name"],
            showlegend=True,
        )
        output.append(triangles)

        # contour lines
        simplices = [biv.faces[surface_index[0] : surface_index[1] + 1, idx] for idx in range(0,3)]
        points_3d = np.vstack(
            (biv.nodes[:, 0], biv.nodes[:, 1], biv.nodes[:, 2])
        ).T

        tri_vertices = list(map(lambda index: points_3d[index], np.asarray(simplices).T))
        lists_coord = [
            [[T[k % 3][c] for k in range(4)] + [None] for T in tri_vertices]
            for c in range(3)
        ]
        xe, ye, ze = [
            functools.reduce(lambda x, y: x + y, lists_coord[k]) for k in range(3)
        ]

        # define the lines to be plotted
        lines = go.Scatter3d(
            x=xe,
            y=ye,
            z=ze,
            mode="lines",
            line=go.scatter3d.Line(color="rgb(0,0,0)", width=1.5),
            showlegend=True,
            name=f"wireframe {surface_type['name']}",
        )
        output.append(lines)        

    return output


def plotly_contours_from_gpdataset(
    dataset: GPDataSet,
    point_size: int = 2
) -> list:
    """Plot contours from the GP Dataset"""
    contours = []
    for contour_type in set(dataset.contour_type):
        contour_idx = np.where(dataset.contour_type == contour_type)[0]

        sz = point_size * 3 if contour_type in POINTS else point_size

        # coordinates
        x, y, z = dataset.points_coordinates[contour_idx,:].T

        trace = go.Scatter3d(
            x=x, y=y, z=z,
            name = contour_type.value,
            mode='markers',
            marker=dict(
                size=sz,
                opacity=1.0,
                color = CONTOUR_COLORS[contour_type])
        )

        contours.append(trace)

    return contours


    
app = typer.Typer(add_completion=False, help="Generate html")

@app.command(name="html")
def generate_html_from_fitted_model(
    input_model: Path = typer.Option(..., "-i", "--input", exists=True, file_okay=True, dir_okay=False, help="Input fitted model files"),
    output_file: Path = typer.Option(..., "-o", "--output", exists=False, file_okay=True, dir_okay=True, help="The generated HTML file."),
    title: str = typer.Option("", "--title", help="Plot title"),
    gp_filename: Path = typer.Option(None, "--gp-filename", help="Contours from GPDataset file."),
    slice_info_filename: Path = typer.Option(None, "--slice-info-filename", help="Slice info file")
):
    """Generate HTML interactive plot."""
    # extract
    logger.info(f"Generating HTML files from {input_model} to {output_file}")

    # read the model
    biv = BivMesh.from_fitted_model(input_model)
    tracers = plotly_surface(biv)

    # read dataset if needed
    if gp_filename:
        gp_dataset = GPDataSet(gp_filename, slice_info_filename)
        tracers += plotly_contours_from_gpdataset(gp_dataset)

    # PLOTTING
    figure = go.Figure(data=tracers)
    figure.update_layout(
        paper_bgcolor='white',                
        title=title,
    )
    figure.update_scenes(xaxis_visible=False, yaxis_visible=False,zaxis_visible=False)

    plot(
        figure,
        filename=str(output_file),
        auto_open=False,
    )
    