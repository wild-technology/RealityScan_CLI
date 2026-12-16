"""modules.hemisphere_relabel: an export relabelled to the other hemisphere
twin of its UTM zone - labels only, verified, recorded, undoable.

Every NA167 H2075 alignment was georeferenced under UTM zone 53 SOUTH: the
cameras' 53N flight-log numbers were imported under a ``+south`` coordinate
system (FINDINGS 2026-10-02 [NA167 H2075]). On 2026-10-03 the owner chose
remedy (A): export under EPSG:32753, which returns exactly the nav's
numbers, and relabel the result EPSG:32653. The relabel proof session of
that day (<NA167>/_run/relabel_proof_2026-10-03/cases) exported every
deliverable format that way; the sidecar text below is those files' own,
verbatim - each file is its <Model> and <ModelExport> tags followed by the
<CalibrationExportSettings> tag every one of them shares, CRLF as written.
The native 32653 text is the export-frame probe's (2026-10-02, a_obj_t2_r0
and a_las_t1_r0), and the epsg.xml lines are RealityScan 2.2's own
(C:/Program Files/Epic Games/RealityScan_2.2/epsg.xml, read 2026-10-03).
The LAS is synthesised around the real header fields and the real GeoKey
records, byte for byte.

Hermetic: everything is written into tmp_path. Nothing reads the NA167
folder, the RealityScan install or the registry, and nothing launches
RealityScan.
"""
import hashlib
import json
import os
import struct
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("numpy")
pytest.importorskip("pyproj")

from modules import cesium_placement as cp  # noqa: E402
from modules import export_oracle as oracle  # noqa: E402
from modules import hemisphere_relabel as hr  # noqa: E402

REASON = ("owner remedy (A) 2026-10-03: exported under epsg:32753, relabel "
          "to epsg:32653 (FINDINGS 2026-10-02 [NA167 H2075])")
WHEN = "2026-10-03 12:00:00 -0400"

# The envelope of the NA167 H2075 dive, from raw/nav/flight_log_53N.txt
# (every row read 2026-10-02), and of another dive, NA168 H2080.
NA167_NAV = {"east": (383540.755388, 384311.665131),
             "north": (627037.037624, 628000.016275),
             "alt": (-1325.166482, -968.15514)}
NA168_NAV = {"east": (348265.0, 349295.2), "north": (396250.0, 396914.1),
             "alt": (-1030.9, -532.1)}
NA167_NAV_LOG = ("filename;X (East);Y (North);Alt\n"
                 "a.png;383540.755388;627037.037624;-1325.166482\n"
                 "b.png;384311.665131;628000.016275;-968.15514\n")

NAME_53S = "epsg:32753 - WGS 84 / UTM zone 53S"
NAME_53N = "epsg:32653 - WGS 84 / UTM zone 53N"
PROJ_53S = "+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs"
PROJ_53N = "+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
WKT_53S = ('PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM['
           '"D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
           'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
           'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",'
           '500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER['
           '"Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],'
           'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')
WKT_53N = (WKT_53S.replace("Zone_53S", "Zone_53N")
           .replace('"False_Northing",10000000.0', '"False_Northing",0.0'))

# <CalibrationExportSettings>, the same in every sidecar of the session.
CALIBRATION = """\
<CalibrationExportSettings undistortImagesWicFormat="{1B7CFAF4-713F-473C-BBCD-6137425FAEAF}"
   undistortImagesWicPixlFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90F}"
   undistortDownscaleFactor="0" undistortNamingConvention="0" undistFitMode="0"
   undistResMode="0" undistPrincipalMode="0" undistCutOut="0" undistMaxPixels="0"
   undistBackColor="0" undistortCustomWidth="0" undistortCustomHeight="0"
   undistortCalibration="0" undistortImagesExtension="png" undistortImageNameSuffix=""
   undistortImageLayerType="0" exportUndistorted="0" exportImages="0"
   exportDisabled="0"/>
"""

# cases/048/obj/NA167_H2075_048_0000000.obj.rsInfo (Nira OBJ by parts,
# ModelExportParamsOBJ_NiraParts.xml): every part's sidecar is this file.
# The PROJ string is a CHILD ELEMENT under 32753, and the offset carries the
# "-0" RealityScan wrote.
OBJ_PART_53S = """\
<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone 53S" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs</globalCoordinateSystem>
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="2"
   exportVertexColorSpace="1" exportVertexNormals="0" exportTriangles="1"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="0" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="2" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="obj 000 " exportModelByParts="1"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="0" numberAsciiFormatting="2" authorComment="" exportedLayerCount="1"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
  <Layer0 type="1" textureLayerIndex="0" textureWicContainerFormat="{19E4A5AA-5662-4FC5-A0C0-1758028E1057}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="jpg"
     mapQualityToColor="0"/>
</ModelExport>
""" + CALIBRATION

# cases/048/obj_cesium/NA167_H2075_048.obj.rsInfo (Obj_MetricShifted, one
# file) differs from the part's in one attribute, and cases/108/obj's part in
# the component id and the offset (component 108's own).
OBJ_CESIUM_53S = OBJ_PART_53S.replace('exportModelByParts="1"',
                                      'exportModelByParts="0"')
OBJ_108_53S = (OBJ_PART_53S
               .replace("{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}",
                        "{077FB85B-C8CF-4B8A-ABA3-5FE860D66195}")
               .replace("383676.587746766 0 1 -0 627054.065523816 0 0 1 "
                        "-1246.13599098753",
                        "384046.268705129 0 1 -0 627298.020371601 0 0 1 "
                        "-1050.30085929763"))

# cases/048/fbx/NA167_H2075_048_0000000.fbx.rsInfo (FBX_Parts).
FBX_PART_53S = """\
<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone 53S" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs</globalCoordinateSystem>
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="2"
   exportVertexColorSpace="0" exportVertexNormals="0" exportTriangles="1"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="0" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="2" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="fbx 000 FBX202000" exportModelByParts="1"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="1" numberAsciiFormatting="5" authorComment="" exportedLayerCount="1"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
  <Layer0 type="1" textureLayerIndex="0" textureWicContainerFormat="{1B7CFAF4-713F-473C-BBCD-6137425FAEAF}"
     textureWicPixelFormat="{6FDDC324-4E03-4BFE-B185-3D77768DC90C}" textureExtension="png"
     mapQualityToColor="0"/>
</ModelExport>
""" + CALIBRATION

# cases/048/ply/NA167_H2075_048_dense.ply.rsInfo (PLY_DensePoints, type 2).
PLY_53S = """\
<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone 53S" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs</globalCoordinateSystem>
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 -0 627054.065523816 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="0"
   exportVertexColorSpace="1" exportVertexNormals="1" exportTriangles="1"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="0" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="2" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="ply 000 " exportModelByParts="0"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="0" numberAsciiFormatting="5" authorComment="" exportedLayerCount="0"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
</ModelExport>
""" + CALIBRATION

# cases/048/las/NA167_H2075_048.las.rsInfo (LAS_ProjectOutput, type 1): the
# identity matrix is an ATTRIBUTE here.
LAS_53S = """\
<Model globalCoordinateSystemName="epsg:32753 - WGS 84 / UTM zone 53S" exportCoordinateSystemType="1"
   transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1" componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystem>+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs</globalCoordinateSystem>
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53S",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",10000000.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <Header magic="5786959" version="2"/>
</Model>
<ModelExport exportBinary="1" exportInfoFile="1" exportVertices="1" exportVertexColors="0"
   exportVertexColorSpace="1" exportVertexNormals="0" exportTriangles="0"
   exportTriangleStrips="0" meshColor="1 1 1" tileType="0" exportTextureAlpha="0"
   exportToOneTexture="0" embedTextures="0" shrinkTextures="0" oneTextureMaxSide="8192"
   oneTextureUsePow2TexSide="1" exportCoordinateSystemType="1" settingsAnchor="0 0 0"
   settingsRotation="0 0 0" settingsScale="1 1 1" normalSpace="2" normalRange="0"
   normalFlip="0 1 0" formatAndVersionUID="las 000 " exportModelByParts="0"
   exportRandomPartColor="0" exportCameras="0" exportCamerasAsModelPart="0"
   exportMaterials="0" numberAsciiFormatting="5" authorComment="" exportedLayerCount="0"
   classificationLayer="-1" moreDetails="">
  <Header magic="5786949" version="6"/>
</ModelExport>
""" + CALIBRATION

# The NATIVE 32653 <Model> tags of the export-frame probe (2026-10-02), the
# same component exported under epsg:32653: a_obj_t2_r0 (type 2) and
# a_las_t1_r0 (type 1). The PROJ string is an ATTRIBUTE under 32653.
PROBE_OBJ_53N = """\
<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" exportCoordinateSystemType="2"
   componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <transformToModel>1 0 0 383676.587746766 0 1 0 -9372945.93447618 0 0 1 -1246.13599098753 0 0 0 1</transformToModel>
  <Header magic="5786959" version="2"/>
</Model>
"""
PROBE_LAS_53N = """\
<Model globalCoordinateSystem="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"
   globalCoordinateSystemName="epsg:32653 - WGS 84 / UTM zone 53N" exportCoordinateSystemType="1"
   transformToModel="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1" componentId="{0033F17D-B8D8-4552-8102-0A8E3C4C2E5A}">
  <globalCoordinateSystemWkt>PROJCS["WGS_1984_UTM_Zone_53N",GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],PARAMETER["Central_Meridian",135.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]</globalCoordinateSystemWkt>
  <Header magic="5786959" version="2"/>
</Model>
"""

# RealityScan 2.2's epsg.xml, the six entries these tests use, verbatim.
EPSG_LINES = """\
    <cs id="32653" desc="WGS 84 / UTM zone 53N" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_53N&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,0.0],PARAMETER[&quot;Central_Meridian&quot;,135.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=53 +datum=WGS84 +units=m +no_defs"/>
    <cs id="32654" desc="WGS 84 / UTM zone 54N" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_54N&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,0.0],PARAMETER[&quot;Central_Meridian&quot;,141.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=54 +datum=WGS84 +units=m +no_defs"/>
    <cs id="32655" desc="WGS 84 / UTM zone 55N" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_55N&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,0.0],PARAMETER[&quot;Central_Meridian&quot;,147.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=55 +datum=WGS84 +units=m +no_defs"/>
    <cs id="32753" desc="WGS 84 / UTM zone 53S" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_53S&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,10000000.0],PARAMETER[&quot;Central_Meridian&quot;,135.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=53 +south +datum=WGS84 +units=m +no_defs"/>
    <cs id="32754" desc="WGS 84 / UTM zone 54S" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_54S&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,10000000.0],PARAMETER[&quot;Central_Meridian&quot;,141.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=54 +south +datum=WGS84 +units=m +no_defs"/>
    <cs id="32755" desc="WGS 84 / UTM zone 55S" paramsWKT="PROJCS[&quot;WGS_1984_UTM_Zone_55S&quot;,GEOGCS[&quot;GCS_WGS_1984&quot;,DATUM[&quot;D_WGS_1984&quot;,SPHEROID[&quot;WGS_1984&quot;,6378137.0,298.257223563]],PRIMEM[&quot;Greenwich&quot;,0.0],UNIT[&quot;Degree&quot;,0.0174532925199433]],PROJECTION[&quot;Transverse_Mercator&quot;],PARAMETER[&quot;False_Easting&quot;,500000.0],PARAMETER[&quot;False_Northing&quot;,10000000.0],PARAMETER[&quot;Central_Meridian&quot;,147.0],PARAMETER[&quot;Scale_Factor&quot;,0.9996],PARAMETER[&quot;Latitude_Of_Origin&quot;,0.0],UNIT[&quot;Meter&quot;,1.0]]" params="+proj=utm +zone=55 +south +datum=WGS84 +units=m +no_defs"/>
"""
EPSG_XML = ('<?xml version="1.0" ?>\n<CoordinateSystems authority="epsg">\n'
            + EPSG_LINES + "</CoordinateSystems>\n")

# The LASF_Projection records of NA167_H2075_048.las, read with struct
# (relabel proof under 32753; probe a_las_t1_r0 under 32653 is the same
# but for the last double): GeoKeyDirectory 1.1, eleven keys, a
# user-defined transverse Mercator whose false northing (3083) is
# GeoDoubleParams[4].
REAL_GEOKEYS = (1, 1, 0, 11,
                1024, 0, 1, 1, 2048, 0, 1, 4326, 3072, 0, 1, 32767,
                3074, 0, 1, 32767, 3075, 0, 1, 1, 3076, 0, 1, 9001,
                3080, 34736, 1, 1, 3081, 34736, 1, 0, 3082, 34736, 1, 3,
                3083, 34736, 1, 4, 3092, 34736, 1, 2)
DOUBLES_53S = (0.0, 135.0, 0.9996, 500000.0, 10000000.0)
DOUBLES_53N = (0.0, 135.0, 0.9996, 500000.0, 0.0)
# Its header: scale, offset and the max/min box, as written under 32753.
LAS_SCALE = (1.2180632064216966e-09, 9.140417038626413e-10,
             8.670116295613217e-10)
LAS_OFFSET = (383676.63843288657, 627053.8446430098, -1246.3170018298551)
LAS_BOX = (383679.25420370337, 383674.02266206976, 627055.8075326215,
           627051.8817533981, -1244.4551085336134, -1248.178895126097)
# Where the false northing sits in that file: 227-byte header, a 54-byte
# VLR header and 96 bytes of keys, another 54-byte VLR header, then index 4.
LAS_FALSE_NORTHING_AT = 227 + 54 + 96 + 54 + 8 * 4
assert LAS_FALSE_NORTHING_AT == 463


def vlr(record, description, data, user=b"LASF_Projection"):
    return struct.pack("<H16sHH32s", 0, user, record, len(data),
                       description.encode("ascii")) + data


def las_bytes(keys=REAL_GEOKEYS, doubles=DOUBLES_53S, points=4,
              extra=(), minor=2, encoding=0, geodoubles=True):
    """A LAS laid out as RealityScan writes NA167_H2075_048.las."""
    records = [vlr(34735, "Georeferencing Information",
                   struct.pack("<%dH" % len(keys), *keys))]
    if geodoubles:
        records.append(vlr(34736, "Double Param Array",
                           struct.pack("<%dd" % len(doubles), *doubles)))
    records += list(extra)
    size = 375 if minor >= 4 else 227
    head = bytearray(size)
    head[:4] = b"LASF"
    struct.pack_into("<H", head, 6, encoding)
    head[24:26] = bytes((1, minor))
    head[26:43] = b"Microsoft Windows"
    head[58:72] = b"CaptureReality"
    struct.pack_into("<HH", head, 90, 276, 2026)
    first = size + sum(len(record) for record in records)
    struct.pack_into("<HII", head, 94, size, first, len(records))
    head[104] = 2
    struct.pack_into("<HI", head, 105, 26, points)
    struct.pack_into("<3d", head, 131, *LAS_SCALE)
    struct.pack_into("<3d", head, 155, *LAS_OFFSET)
    struct.pack_into("<6d", head, 179, *LAS_BOX)
    if minor >= 4:
        struct.pack_into("<Q", head, 247, points)
    return bytes(head) + b"".join(records) + bytes(range(26)) * points


def crlf(text):
    return text.replace("\n", "\r\n").encode("ascii")


# A small OBJ that states its own counts, as RealityScan's do.
OBJ_BYTES = (b"# 3 vertices, 1 faces\r\nv 0 0 0\r\nv 1 0 0\r\nv 0 1 0\r\n"
             b"f 1 2 3\r\n")


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def build_tree(root, las=None):
    """One component exported as the relabel proof did, under 32753: Nira
    OBJ parts, the one-file Cesium OBJ, FBX parts, the dense PLY and the
    LAS - plus component 108's part."""
    for index in range(2):
        stem = root / "048" / "obj" / ("NA167_H2075_048_%07d.obj" % index)
        put(stem, OBJ_BYTES)
        put(stem.with_name(stem.name + ".rsInfo"), crlf(OBJ_PART_53S))
    cesium = root / "048" / "obj_cesium" / "NA167_H2075_048.obj"
    put(cesium, OBJ_BYTES)
    put(cesium.with_name(cesium.name + ".rsInfo"), crlf(OBJ_CESIUM_53S))
    fbx = root / "048" / "fbx" / "NA167_H2075_048_0000000.fbx"
    put(fbx, b"Kaydara FBX Binary  \x00\x1a\x00" + bytes(64))
    put(fbx.with_name(fbx.name + ".rsInfo"), crlf(FBX_PART_53S))
    ply = root / "048" / "ply" / "NA167_H2075_048_dense.ply"
    put(ply, b"ply\nformat binary_little_endian 1.0\nend_header\n")
    put(ply.with_name(ply.name + ".rsInfo"), crlf(PLY_53S))
    cloud = root / "048" / "las" / "NA167_H2075_048.las"
    put(cloud, las_bytes() if las is None else las)
    put(cloud.with_name(cloud.name + ".rsInfo"), crlf(LAS_53S))
    part = root / "108" / "obj" / "NA167_H2075_108_0000000.obj"
    put(part, OBJ_BYTES)
    put(part.with_name(part.name + ".rsInfo"), crlf(OBJ_108_53S))
    return root


def epsg_xml(tmp_path):
    path = tmp_path / "rs_install" / "epsg.xml"
    if not path.is_file():
        put(path, EPSG_XML.encode("ascii"))
    return path


def relabel(root, tmp_path, from_crs="epsg:32753", to_crs="epsg:32653",
            **kwargs):
    kwargs.setdefault("reason", REASON)
    kwargs.setdefault("nav_envelope", NA167_NAV)
    kwargs.setdefault("when", WHEN)
    if "labels_from" not in kwargs:
        kwargs.setdefault("epsg_xml", epsg_xml(tmp_path))
    return hr.relabel_directory(root, from_crs, to_crs, **kwargs)


def snapshot(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()}


def sidecars(root):
    return sorted(root.rglob("*.rsInfo"))


def labels_of(data):
    return {key: label.value
            for key, label in hr.read_labels(data, "test").items()}


@pytest.fixture
def tree(tmp_path):
    return build_tree(tmp_path / "cases")


# --------------------------------------------------------------------------
# The relabel itself
# --------------------------------------------------------------------------

def test_every_format_is_relabelled_and_verified(tree, tmp_path):
    result = relabel(tree, tmp_path)
    assert result["ok"] and result["verified"], result["message"]
    assert result["from"] == "EPSG:32753" and result["to"] == "EPSG:32653"
    kinds = sorted((os.path.basename(entry["path"]), entry["kind"])
                   for entry in result["files"])
    assert ("NA167_H2075_048.las", "las") in kinds
    assert len([kind for _, kind in kinds if kind == "rsinfo"]) == 7
    assert all(entry["changed"] for entry in result["files"])
    for sidecar in sidecars(tree):
        info = cp.parse_rsinfo(sidecar)
        assert info.epsg == "EPSG:32653"
        assert info.crs_proj == PROJ_53N
        assert info.crs_wkt == WKT_53N
    assert (tree / hr.RECORD_NAME).is_file()


def test_the_labels_are_the_ones_realityscan_writes_natively(tree, tmp_path):
    """The proof the task asked for: the real 32753 sidecars, relabelled,
    carry exactly the labels of the probe's NATIVE 32653 sidecars - name,
    PROJ string and WKT - with each label left in the form it was found in
    (the PROJ string stays an element; RealityScan writes it as an
    attribute under 32653)."""
    assert relabel(tree, tmp_path)["ok"]
    native = {"obj": hr.read_labels(crlf(PROBE_OBJ_53N), "probe"),
              "las": hr.read_labels(crlf(PROBE_LAS_53N), "probe")}
    assert ({key: label.value for key, label in native["obj"].items()}
            == {key: label.value for key, label in native["las"].items()})
    for sidecar in sidecars(tree):
        got = hr.read_labels(sidecar.read_bytes(), sidecar.name)
        assert ({key: label.value for key, label in got.items()}
                == {key: label.value for key, label in native["obj"].items()})
        assert got["proj"].form == "element"
        assert native["obj"]["proj"].form == "attribute"
        assert got["name"].form == native["obj"]["name"].form == "attribute"
        assert got["wkt"].form == native["obj"]["wkt"].form == "element"
    # And the reader every consumer uses reads the two alike.
    probe = put(tmp_path / "probe" / "m.obj.rsInfo", crlf(PROBE_OBJ_53N))
    native_info = cp.parse_rsinfo(probe)
    for sidecar in sidecars(tree):
        info = cp.parse_rsinfo(sidecar)
        assert ((info.crs_name, info.crs_proj, info.crs_wkt)
                == (native_info.crs_name, native_info.crs_proj,
                    native_info.crs_wkt))


def test_labels_from_a_native_sidecar_write_the_same_bytes(tmp_path):
    first = build_tree(tmp_path / "a")
    second = build_tree(tmp_path / "b")
    assert relabel(first, tmp_path)["ok"]
    probe = put(tmp_path / "probe" / "m.obj.rsInfo", crlf(PROBE_OBJ_53N))
    assert relabel(second, tmp_path, labels_from=probe)["ok"]
    left, right = snapshot(first), snapshot(second)
    left.pop(hr.RECORD_NAME)
    right.pop(hr.RECORD_NAME)
    assert left == right


def test_only_the_label_strings_change_in_a_sidecar(tree, tmp_path):
    before = snapshot(tree)
    assert relabel(tree, tmp_path)["ok"]
    after = snapshot(tree)
    assert set(after) == set(before) | {hr.RECORD_NAME}
    for name, data in before.items():
        if name.endswith(".rsInfo"):
            expected = (data.replace(NAME_53S.encode(), NAME_53N.encode())
                        .replace(PROJ_53S.encode(), PROJ_53N.encode())
                        .replace(WKT_53S.encode(), WKT_53N.encode()))
            assert after[name] == expected
            assert expected != data
            if b"<transformToModel>" in data:
                assert b"0 1 -0 627054.065523816" in after[name] or \
                    b"0 1 -0 627298.020371601" in after[name]
            assert after[name].count(b"\r\n") == data.count(b"\r\n")
        elif not name.endswith(".las"):
            assert after[name] == data


def test_a_las_changes_in_its_eight_false_northing_bytes_only(tree,
                                                              tmp_path):
    name = "048/las/NA167_H2075_048.las"
    before = snapshot(tree)[name]
    assert relabel(tree, tmp_path)["ok"]
    after = snapshot(tree)[name]
    assert len(after) == len(before)
    changed = [index for index in range(len(before))
               if before[index] != after[index]]
    assert changed
    assert all(LAS_FALSE_NORTHING_AT <= index < LAS_FALSE_NORTHING_AT + 8
               for index in changed)
    assert after[LAS_FALSE_NORTHING_AT:LAS_FALSE_NORTHING_AT + 8] == \
        struct.pack("<d", 0.0)
    # What the probe's native 32653 LAS carries there.
    assert after == las_bytes(doubles=DOUBLES_53N)


def test_the_record_says_who_why_when_and_every_byte(tree, tmp_path):
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    assert record["status"] == hr.STATUS_COMPLETE
    assert record["reason"] == REASON and record["when"] == WHEN
    assert record["from"] == "EPSG:32753" and record["to"] == "EPSG:32653"
    assert "requested_by" in record and record["sanction"] == hr.SANCTION
    assert record["labels"]["from"] == {"name": NAME_53S, "proj": PROJ_53S,
                                        "wkt": WKT_53S}
    assert record["labels"]["to"] == {"name": NAME_53N, "proj": PROJ_53N,
                                      "wkt": WKT_53N}
    after = snapshot(tree)
    for entry in record["files"]:
        assert entry["sha256_before"] == hashlib.sha256(
            before[entry["path"]]).hexdigest()
        assert entry["sha256_after"] == hashlib.sha256(
            after[entry["path"]]).hexdigest()
        if entry["kind"] == "rsinfo":
            assert sorted(edit["before"] for edit in entry["edits"]) == \
                sorted([NAME_53S, PROJ_53S, WKT_53S])
        else:
            (edit,) = entry["edits"]
            assert edit["offset"] == LAS_FALSE_NORTHING_AT
            assert bytes.fromhex(edit["before"]) == struct.pack("<d", 1e7)
            assert edit["before_value"] == 1e7 and edit["after_value"] == 0.0
    assert {os.path.basename(entry["path"]) for entry in result["files"]} \
        == {os.path.basename(entry["path"]) for entry in record["files"]}
    assert record["verification"]["blocks"] == 0
    assert record["verification"]["nav_envelope"]["north"] == list(
        NA167_NAV["north"])


def test_a_second_run_is_a_no_op_that_says_so(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert result["ok"] and result["already"]
    assert "already relabelled" in result["message"]
    assert not any(entry["changed"] for entry in result["files"])
    assert snapshot(tree) == before


def test_a_dry_run_changes_nothing_and_says_it_would_verify(tree, tmp_path):
    before = snapshot(tree)
    dry = relabel(tree, tmp_path, dry_run=True)
    assert dry["ok"] and dry["dry_run"] and dry["verified"]
    assert snapshot(tree) == before
    assert all(entry["would_change"] and not entry["changed"]
               for entry in dry["files"])
    real = relabel(tree, tmp_path)
    assert ({entry["path"]: entry["sha256_after"] for entry in dry["files"]}
            == {entry["path"]: entry["sha256_after"]
                for entry in real["files"]})


def test_a_dry_run_that_would_not_verify_says_so(tree, tmp_path):
    before = snapshot(tree)
    result = relabel(tree, tmp_path, dry_run=True, nav_envelope=NA168_NAV)
    assert not result["ok"] and result["blocks"]
    assert snapshot(tree) == before


# --------------------------------------------------------------------------
# Refusals: nothing left changed
# --------------------------------------------------------------------------

@pytest.mark.parametrize("from_crs,to_crs", [
    ("epsg:32753", "epsg:32654"),      # another zone
    ("epsg:32753", "epsg:32753"),      # the same code
    ("epsg:32653", "epsg:32653"),
    ("epsg:4326", "epsg:32653"),       # not UTM
    ("epsg:32753", "epsg:2193"),
])
def test_anything_but_the_two_twins_of_one_zone_is_refused(
        tree, tmp_path, from_crs, to_crs):
    before = snapshot(tree)
    result = relabel(tree, tmp_path, from_crs=from_crs, to_crs=to_crs)
    assert not result["ok"]
    assert "not a hemisphere relabel" in result["message"]
    assert snapshot(tree) == before


@pytest.mark.parametrize("arguments", [
    dict(from_crs="32753"), dict(to_crs="utm53n"), dict(reason="  "),
])
def test_arguments_that_describe_no_relabel_are_usage_errors(
        tree, tmp_path, arguments):
    with pytest.raises(hr.RelabelError) as caught:
        relabel(tree, tmp_path, **arguments)
    assert caught.value.usage


def test_the_twin_an_export_is_pinned_to_for_a_relabel():
    # export_deliverables --relabel-to epsg:32653 exports under this code.
    assert hr.twin_crs("epsg:32653") == "epsg:32753"
    assert hr.twin_crs("EPSG:32753") == "epsg:32653"
    assert hr.twin_crs("epsg:32601") == "epsg:32701"
    for wrong in ("epsg:4326", "epsg:2193", "utm53n"):
        with pytest.raises(hr.RelabelError) as caught:
            hr.twin_crs(wrong)
        assert caught.value.usage


# --------------------------------------------------------------------------
# preflight: what the export driver asks before the boot (integration
# 2026-10-03) - found after the export, any of these leaves every
# deliverable labelled with the twin, hours later
# --------------------------------------------------------------------------

def test_preflight_passes_what_a_relabel_would_run_with(tmp_path):
    assert hr.preflight("epsg:32753", "epsg:32653",
                        epsg_xml=epsg_xml(tmp_path)) == []
    native = put(tmp_path / "native.obj.rsInfo", crlf(PROBE_OBJ_53N))
    assert hr.preflight("epsg:32753", "epsg:32653", labels_from=native) == []


def test_preflight_names_each_thing_that_would_stop_the_relabel(tmp_path):
    (problem,) = hr.preflight("epsg:32753", "epsg:32654",
                              epsg_xml=epsg_xml(tmp_path))
    assert "not a hemisphere relabel" in problem
    (problem,) = hr.preflight("epsg:32753", "epsg:32653",
                              epsg_xml=tmp_path / "absent" / "epsg.xml")
    assert "epsg.xml was not found" in problem
    # RealityScan's labels for the two codes differ in more than the
    # hemisphere: replacing one with the other would change something else.
    assert EPSG_XML.count("Central_Meridian&quot;,135.0") == 2
    other = put(tmp_path / "other" / "epsg.xml", EPSG_XML.replace(
        "Central_Meridian&quot;,135.0", "Central_Meridian&quot;,136.0", 1)
        .encode("ascii"))
    (problem,) = hr.preflight("epsg:32753", "epsg:32653", epsg_xml=other)
    assert "not the ones RealityScan writes" in problem \
        or "differ in more than the hemisphere" in problem
    native = put(tmp_path / "native.las.rsInfo", crlf(PROBE_LAS_53N))
    (problem,) = hr.preflight("epsg:32753", "epsg:32655", labels_from=native)
    assert "not a hemisphere relabel" in problem


def test_preflight_says_when_the_oracle_cannot_be_imported(tmp_path,
                                                           monkeypatch):
    monkeypatch.setitem(sys.modules, "pyproj", None)
    (problem,) = hr.preflight("epsg:32753", "epsg:32653",
                              epsg_xml=epsg_xml(tmp_path))
    assert problem.startswith("pyproj cannot be imported")


@pytest.mark.parametrize("cs_type,word", [("0", "local scene frame"),
                                          ("3", "Earth-centred")])
def test_types_0_and_3_cannot_be_relabelled_into_anything(tree, tmp_path,
                                                          cs_type, word):
    sidecar = tree / "048" / "obj" / "NA167_H2075_048_0000001.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(
        b'exportCoordinateSystemType="2"',
        b'exportCoordinateSystemType="%s"' % cs_type.encode()))
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and word in result["message"]
    assert snapshot(tree) == before


def test_a_half_relabelled_folder_without_a_record_is_refused(tree,
                                                              tmp_path):
    sidecar = tree / "048" / "fbx" / "NA167_H2075_048_0000000.fbx.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes()
                        .replace(NAME_53S.encode(), NAME_53N.encode())
                        .replace(PROJ_53S.encode(), PROJ_53N.encode())
                        .replace(WKT_53S.encode(), WKT_53N.encode()))
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"]
    assert "HALF relabelled" in result["message"]
    assert "re-export" in result["message"]
    assert snapshot(tree) == before


def test_a_half_relabelled_folder_with_a_record_names_the_undo(tree,
                                                               tmp_path):
    original = (tree / "048" / "ply" /
                "NA167_H2075_048_dense.ply.rsInfo").read_bytes()
    assert relabel(tree, tmp_path)["ok"]
    (tree / "048" / "ply" / "NA167_H2075_048_dense.ply.rsInfo").write_bytes(
        original)
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "--undo" in result["message"]
    assert snapshot(tree) == before


def test_labels_that_disagree_within_one_sidecar_are_refused(tree, tmp_path):
    sidecar = tree / "108" / "obj" / "NA167_H2075_108_0000000.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(WKT_53S.encode(),
                                                     WKT_53N.encode()))
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"]
    assert "consistently in all three label forms" in result["message"]
    assert snapshot(tree) == before


def test_a_sidecar_missing_a_label_form_is_refused(tree, tmp_path):
    sidecar = tree / "048" / "obj" / "NA167_H2075_048_0000000.obj.rsInfo"
    data = sidecar.read_bytes()
    start = data.index(b"  <globalCoordinateSystem>")
    end = data.index(b"\r\n", start) + 2
    sidecar.write_bytes(data[:start] + data[end:])
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "globalCoordinateSystem" in result["message"]


def test_a_verification_failure_after_writing_rolls_back_byte_identically(
        tree, tmp_path, monkeypatch):
    before = snapshot(tree)
    judged = hr._oracle_blocks

    def oracle_after_writing_blocks(plan, nav, dive, texts):
        if texts is None:
            return ["048/obj/x [shift-outside-crs] the injected failure"]
        return judged(plan, nav, dive, texts)

    monkeypatch.setattr(hr, "_oracle_blocks", oracle_after_writing_blocks)
    result = relabel(tree, tmp_path)
    assert not result["ok"]
    assert "rolled back" in result["message"]
    assert "injected failure" in result["message"]
    assert snapshot(tree) == before          # record gone too


def test_a_rollback_restores_an_earlier_undone_record(tree, tmp_path,
                                                      monkeypatch):
    assert relabel(tree, tmp_path)["ok"]
    assert hr.undo_directory(tree, when=WHEN)["ok"]
    before = snapshot(tree)
    monkeypatch.setattr(hr, "_oracle_blocks",
                        lambda plan, nav, dive, texts:
                        [] if texts is not None else ["x [y] z"])
    assert not relabel(tree, tmp_path)["ok"]
    assert snapshot(tree) == before


def test_a_relabel_the_oracle_would_refuse_writes_nothing(tree, tmp_path):
    before = snapshot(tree)
    result = relabel(tree, tmp_path, nav_envelope=NA168_NAV)
    assert not result["ok"] and not result["verified"]
    assert any("shift-outside-crs" in block or "coordinates-outside-crs"
               in block for block in result["blocks"])
    assert "Nothing was changed" in result["message"]
    assert snapshot(tree) == before


def test_a_flight_log_tagged_with_the_source_code_is_refused(tree, tmp_path):
    before = snapshot(tree)
    result = relabel(tree, tmp_path, dive_crs="EPSG:32753")
    assert not result["ok"] and "correct survey" in result["message"]
    assert snapshot(tree) == before


# A survey at about 30 S in zone 55, exported under its own code, 32755.
# Read as labelled it is a real place; relabelled 55N it would be 60.27 N
# - another real place (cesium_placement's twin-label case, mirrored).
SOUTHERN_OFFSET = "519289.6 0 1 0 6681197.8 0 0 1 -850.0"
# The nav of that survey, read in 55N: where its offset lands relabelled.
ZONE55_NAV = {"east": (519000.0, 519600.0), "north": (6681000.0, 6681400.0),
              "alt": (-900.0, -800.0)}


def zone55_tree(root, xml):
    table = hr.labels_from_epsg_xml(xml, (32755,))[32755]
    text = (OBJ_PART_53S.replace(NAME_53S, table["name"])
            .replace(PROJ_53S, table["proj"]).replace(WKT_53S, table["wkt"])
            .replace("383676.587746766 0 1 -0 627054.065523816 0 0 1 "
                     "-1246.13599098753", SOUTHERN_OFFSET))
    obj = root / "obj" / "m_0000000.obj"
    put(obj, OBJ_BYTES)
    put(obj.with_name(obj.name + ".rsInfo"), crlf(text))
    return root


def test_a_relabel_that_could_move_a_correct_survey_needs_a_tagged_log(
        tmp_path):
    """The nav cannot tell the two mistakes apart here - the offset lands
    inside it either way - so the nav envelope, required as it is, is not
    enough: only the zone tag is."""
    root = zone55_tree(tmp_path / "zone55", epsg_xml(tmp_path))
    before = snapshot(root)
    result = relabel(root, tmp_path, from_crs="epsg:32755",
                     to_crs="epsg:32655", nav_envelope=ZONE55_NAV)
    assert not result["ok"]
    assert "ZONE-TAGGED" in result["message"]
    assert snapshot(root) == before
    tagged = relabel(root, tmp_path, from_crs="epsg:32755",
                     to_crs="epsg:32655", nav_envelope=ZONE55_NAV,
                     dive_crs="EPSG:32655")
    assert tagged["ok"], tagged["message"]


# --------------------------------------------------------------------------
# The nav is required (review 2026-10-03): a wrong zone passes every other
# check
# --------------------------------------------------------------------------

# Component 048's 53S offset as RealityScan would export it under 54S, the
# twin a typo of --relabel-to epsg:32654 pins (pyproj, EPSG:32753 ->
# EPSG:32754). Read as 54S it is 84.31 S, 124.44 E - no place a dive could
# be, so the position check lets it through; relabelled 54N it is 5.530 N,
# 139.367 E, inside 32654's area of use and 600 km east of the site.
WRONG_ZONE_OFFSET = ("319060.735070524 0 1 -0 611546.461080739 0 0 1 "
                     "-1246.13599098753")


def wrong_zone_tree(root, xml):
    table = hr.labels_from_epsg_xml(xml, (32754,))[32754]
    text = (OBJ_PART_53S.replace(NAME_53S, table["name"])
            .replace(PROJ_53S, table["proj"]).replace(WKT_53S, table["wkt"])
            .replace("383676.587746766 0 1 -0 627054.065523816 0 0 1 "
                     "-1246.13599098753", WRONG_ZONE_OFFSET))
    for index in range(2):
        obj = root / "obj" / ("NA167_H2075_048_%07d.obj" % index)
        put(obj, OBJ_BYTES)
        put(obj.with_name(obj.name + ".rsInfo"), crlf(text))
    return root


def test_a_relabel_without_the_nav_is_refused(tmp_path):
    """The reviewer's wrong-zone case: without the flight log it relabelled
    and verified clean; the nav is the only check that catches it."""
    root = wrong_zone_tree(tmp_path / "zone54", epsg_xml(tmp_path))
    before = snapshot(root)
    for dry_run in (True, False):
        blind = relabel(root, tmp_path, from_crs="epsg:32754",
                        to_crs="epsg:32654", nav_envelope=None,
                        dry_run=dry_run)
        assert not blind["ok"], blind["message"]
        assert "no flight log was given" in blind["message"]
        assert snapshot(root) == before
    seen = relabel(root, tmp_path, from_crs="epsg:32754", to_crs="epsg:32654",
                   nav_envelope=NA167_NAV)
    assert not seen["ok"] and any("shift-outside-crs" in block
                                  for block in seen["blocks"])
    assert snapshot(root) == before


def test_the_command_line_wants_the_flight_log_for_a_relabel(tree, tmp_path,
                                                             capsys):
    before = snapshot(tree)
    assert cli(tree, "--from", "epsg:32753", "--to", "epsg:32653",
               "--reason", REASON, "--epsg-xml",
               epsg_xml(tmp_path)) == hr.EXIT_USAGE
    assert "--flight-log required" in capsys.readouterr().err
    assert snapshot(tree) == before


def test_without_epsg_xml_or_a_native_sidecar_it_refuses(tree, tmp_path,
                                                         monkeypatch):
    monkeypatch.setattr(hr, "default_epsg_xml", lambda: None)
    before = snapshot(tree)
    result = hr.relabel_directory(tree, "epsg:32753", "epsg:32653",
                                  reason=REASON, nav_envelope=NA167_NAV)
    assert not result["ok"] and "--epsg-xml" in result["message"]
    assert snapshot(tree) == before


def test_a_native_sidecar_of_another_code_is_a_usage_error(tree, tmp_path):
    other = put(tmp_path / "s" / "m.obj.rsInfo", crlf(OBJ_PART_53S))
    with pytest.raises(hr.RelabelError) as caught:
        relabel(tree, tmp_path, labels_from=other)
    assert caught.value.usage


def test_a_model_without_a_sidecar_is_refused(tree, tmp_path):
    put(tree / "048" / "obj" / "NA167_H2075_048_0000009.obj", OBJ_BYTES)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "has no .rsInfo sidecar" in result["message"]


def test_a_sidecar_without_its_model_is_refused(tree, tmp_path):
    (tree / "048" / "ply" / "NA167_H2075_048_dense.ply").unlink()
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "not beside it" in result["message"]


@pytest.mark.parametrize("suffix,word", [(".laz", "LASzip"),
                                         (".glb", "coordinate system of its "
                                                  "own")])
def test_a_format_that_may_carry_its_own_crs_is_refused(tree, tmp_path,
                                                        suffix, word):
    model = tree / "048" / "other" / ("m" + suffix)
    put(model, b"x" * 64)
    put(model.with_name(model.name + ".rsInfo"), crlf(LAS_53S))
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and word in result["message"]
    assert snapshot(tree) == before


def test_nothing_to_relabel_is_refused(tmp_path):
    (tmp_path / "empty").mkdir()
    result = relabel(tmp_path / "empty", tmp_path)
    assert not result["ok"] and "nothing to relabel" in result["message"]


def test_exports_already_in_the_target_without_a_record_are_refused(
        tmp_path):
    root = tmp_path / "native"
    obj = put(root / "m.obj", OBJ_BYTES)
    put(obj.with_name("m.obj.rsInfo"), crlf(PROBE_OBJ_53N.replace(
        "-9372945.93447618", "627054.065523816")))
    result = relabel(root, tmp_path)
    assert not result["ok"] and "no relabel record" in result["message"]


# --------------------------------------------------------------------------
# The LAS layout
# --------------------------------------------------------------------------

def _keys(**changes):
    keys = list(REAL_GEOKEYS)
    for key, value in changes.items():
        index = keys.index(int(key[1:]), 4)
        keys[index + 3] = value
    return tuple(keys)


@pytest.mark.parametrize("las,word", [
    (las_bytes(doubles=(0.0, 135.0, 0.9996, 500000.0, 5000000.0)),
     "neither"),
    (las_bytes(doubles=(0.0, 141.0, 0.9996, 500000.0, 1e7)), "3080"),
    (las_bytes(doubles=(0.0, 135.0, 0.9995, 500000.0, 1e7)), "3092"),
    (las_bytes(keys=_keys(k3075=2)), "3075"),
    (las_bytes(keys=REAL_GEOKEYS[:3] + (12,) + REAL_GEOKEYS[4:]
               + (1025, 0, 1, 1)), "extra [1025]"),
    (las_bytes(geodoubles=False), "34736"),
    (las_bytes(extra=[vlr(34737, "GeoAsciiParamsTag", b"WGS 84 / UTM zone "
                                                      b"53S|\x00")]),
     "34737"),
    (las_bytes(keys=_keys(k3072=32754)), "32754"),
    (las_bytes(minor=4, encoding=0x10), "WKT"),
])
def test_any_las_layout_but_the_one_realityscan_writes_is_refused(
        tree, tmp_path, las, word):
    (tree / "048" / "las" / "NA167_H2075_048.las").write_bytes(las)
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and word in result["message"], result["message"]
    assert snapshot(tree) == before


def test_an_epsg_projected_code_is_patched_from_twin_to_twin(tmp_path):
    keys = (1, 1, 0, 3, 1024, 0, 1, 1, 3072, 0, 1, 32753, 3076, 0, 1, 9001)
    root = build_tree(tmp_path / "epsg_las",
                      las=las_bytes(keys=keys, geodoubles=False))
    name = "048/las/NA167_H2075_048.las"
    before = snapshot(root)[name]
    assert relabel(root, tmp_path)["ok"]
    after = snapshot(root)[name]
    changed = [index for index in range(len(before))
               if before[index] != after[index]]
    at = 227 + 54 + 2 * (4 + 4 * 1 + 3)
    assert changed and all(at <= index < at + 2 for index in changed)
    assert struct.unpack("<H", after[at:at + 2])[0] == 32653


# --------------------------------------------------------------------------
# Undo
# --------------------------------------------------------------------------

def test_undo_restores_every_file_byte_identically(tree, tmp_path):
    before = snapshot(tree)
    assert relabel(tree, tmp_path)["ok"]
    result = hr.undo_directory(tree, when=WHEN)
    assert result["ok"] and all(item["restored"] for item in result["files"])
    after = snapshot(tree)
    record = json.loads(after.pop(hr.RECORD_NAME))
    assert after == before
    assert record["status"] == hr.STATUS_UNDONE
    assert record["undone_when"] == WHEN
    again = hr.undo_directory(tree)
    assert again["ok"] and "already undone" in again["message"]


def test_a_relabel_after_an_undo_keeps_the_earlier_record(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    assert hr.undo_directory(tree, when=WHEN)["ok"]
    assert relabel(tree, tmp_path, reason="again")["ok"]
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    assert record["status"] == hr.STATUS_COMPLETE
    assert record["reason"] == "again"
    assert [old["status"] for old in record["previous"]] == [
        hr.STATUS_UNDONE]
    assert record["previous"][0]["reason"] == REASON


def test_files_put_back_by_hand_need_the_undo_first(tree, tmp_path):
    before = snapshot(tree)
    assert relabel(tree, tmp_path)["ok"]
    record = (tree / hr.RECORD_NAME).read_bytes()
    for name, data in before.items():
        (tree / name).write_bytes(data)
    refused = relabel(tree, tmp_path)
    assert not refused["ok"] and "--undo" in refused["message"]
    assert (tree / hr.RECORD_NAME).read_bytes() == record
    undone = hr.undo_directory(tree)
    assert undone["ok"]
    assert not any(item["restored"] for item in undone["files"])
    assert relabel(tree, tmp_path)["ok"]


def test_undo_refuses_a_file_edited_after_the_relabel(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    sidecar = tree / "048" / "obj" / "NA167_H2075_048_0000000.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(
        b'authorComment=""', b'authorComment="x"'))
    before = snapshot(tree)
    result = hr.undo_directory(tree)
    assert not result["ok"] and "edited after the relabel" in result["message"]
    assert snapshot(tree) == before


def test_undo_with_no_record_is_refused(tree):
    result = hr.undo_directory(tree)
    assert not result["ok"] and "changed nothing here" in result["message"]


def test_an_interrupted_relabel_is_refused_blocked_and_undone(tree, tmp_path,
                                                              monkeypatch):
    before = snapshot(tree)
    applied = []
    real_apply = hr._apply

    def apply_two_then_die(item):
        if len(applied) == 2:
            raise KeyboardInterrupt
        real_apply(item)
        applied.append(item)

    monkeypatch.setattr(hr, "_apply", apply_two_then_die)
    with pytest.raises(KeyboardInterrupt):
        relabel(tree, tmp_path)
    monkeypatch.setattr(hr, "_apply", real_apply)
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    assert record["status"] == hr.STATUS_IN_PROGRESS
    refused = relabel(tree, tmp_path)
    assert not refused["ok"] and "--undo" in refused["message"]
    verdict = oracle.verify_dir(tree, crs="epsg:32653",
                                nav_envelope=NA167_NAV)
    codes = {finding["code"] for entry in verdict["files"]
             for finding in entry["findings"]
             if finding["severity"] == "BLOCK"}
    assert "relabel-incomplete" in codes
    assert hr.undo_directory(tree, when=WHEN)["ok"]
    after = snapshot(tree)
    after.pop(hr.RECORD_NAME)
    assert after == before


# --------------------------------------------------------------------------
# The export oracle reads the record
# --------------------------------------------------------------------------

def findings_of(result, severity):
    return [(os.path.basename(entry["sidecar"]), finding)
            for entry in result["files"] for finding in entry["findings"]
            if finding["severity"] == severity]


@pytest.mark.parametrize("folder", [".", "048/obj", "048/las", "108/obj"])
def test_a_relabelled_folder_verifies_with_one_provenance_warning(
        tree, tmp_path, folder):
    assert relabel(tree, tmp_path)["ok"]
    result = oracle.verify_dir(tree / folder, crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    assert result["ok"], findings_of(result, "BLOCK")
    warned = [finding for name, finding in findings_of(result, "WARN")
              if finding["code"] == oracle.RELABEL_CODE]
    assert len(warned) == 1
    message = warned[0]["message"]
    assert str(tree / hr.RECORD_NAME) in message
    assert REASON in message and "EPSG:32753 -> EPSG:32653" in message
    assert WHEN in message


def test_before_the_relabel_the_oracle_blocks_the_same_folder(tree):
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    codes = {finding["code"] for _, finding in findings_of(result, "BLOCK")}
    assert "crs-mismatch" in codes and not result["ok"]


def test_a_label_edited_after_the_relabel_is_blocked(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    sidecar = tree / "048" / "obj" / "NA167_H2075_048_0000001.obj.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(NAME_53N.encode(),
                                                     NAME_53S.encode()))
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    blocked = {(name, finding["code"])
               for name, finding in findings_of(result, "BLOCK")}
    assert (sidecar.name, "relabel-disagrees") in blocked
    assert not result["ok"]


def test_any_other_edit_after_the_relabel_is_blocked_too(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    sidecar = tree / "048" / "ply" / "NA167_H2075_048_dense.ply.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(b'authorComment=""',
                                                     b'authorComment="x"'))
    result = oracle.verify_dir(tree / "048" / "ply", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    messages = [finding["message"] for _, finding in
                findings_of(result, "BLOCK")
                if finding["code"] == "relabel-disagrees"]
    assert messages and "sha256" in messages[0]


def test_a_las_put_back_after_the_relabel_is_blocked(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    (tree / "048" / "las" / "NA167_H2075_048.las").write_bytes(las_bytes())
    result = oracle.verify_dir(tree / "048" / "las", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    messages = [finding["message"] for _, finding in
                findings_of(result, "BLOCK")
                if finding["code"] == "relabel-disagrees"]
    assert messages and "false northing back" in messages[0]


def test_a_sidecar_added_after_the_relabel_is_blocked(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    added = tree / "048" / "obj" / "NA167_H2075_048_0000002.obj"
    put(added, OBJ_BYTES)
    put(added.with_name(added.name + ".rsInfo"),
        (tree / "048" / "obj" / "NA167_H2075_048_0000000.obj.rsInfo")
        .read_bytes())
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    assert ("NA167_H2075_048_0000002.obj.rsInfo", "relabel-unlisted") in {
        (name, finding["code"])
        for name, finding in findings_of(result, "BLOCK")}


def test_an_unreadable_record_is_blocked(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    (tree / hr.RECORD_NAME).write_text("{not json", encoding="utf-8")
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    assert (hr.RECORD_NAME, "relabel-record-unreadable") in {
        (name, finding["code"])
        for name, finding in findings_of(result, "BLOCK")}


def test_an_undone_record_says_nothing(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    assert hr.undo_directory(tree)["ok"]
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32753")
    codes = {finding["code"] for entry in result["files"]
             for finding in entry["findings"]}
    assert not {code for code in codes if code.startswith("relabel")}
    assert oracle.RELABEL_CODE not in codes


def test_a_record_further_down_blocks_a_relabel_of_the_tree(tree, tmp_path):
    assert relabel(tree / "048" / "obj", tmp_path)["ok"]
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "further down" in result["message"]


def test_a_folder_inside_a_relabelled_tree_is_relabelled_there(tree,
                                                               tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    result = relabel(tree / "048" / "obj", tmp_path)
    assert not result["ok"] and "governs it" in result["message"]


# --------------------------------------------------------------------------
# The command line
# --------------------------------------------------------------------------

def cli(*arguments):
    return hr.main([str(argument) for argument in arguments])


def test_the_command_line_relabels_verifies_and_undoes(tree, tmp_path,
                                                       capsys):
    log = put(tmp_path / "flight_log_53N.txt", NA167_NAV_LOG.encode())
    before = snapshot(tree)
    common = ("--from", "epsg:32753", "--to", "epsg:32653", "--reason",
              REASON, "--flight-log", log, "--epsg-xml", epsg_xml(tmp_path))
    assert cli(tree, *common, "--dry-run") == hr.EXIT_OK
    assert snapshot(tree) == before
    assert cli(tree, *common, "--json") == hr.EXIT_OK
    out = capsys.readouterr().out
    result = json.loads(out[out.index("{"):])
    assert result["ok"] and result["verified"]
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    assert record["when"]                 # the CLI read the clock
    assert cli(tree, *common) == hr.EXIT_OK      # idempotent
    assert "already relabelled" in capsys.readouterr().out
    assert cli(tree, "--undo") == hr.EXIT_OK
    after = snapshot(tree)
    after.pop(hr.RECORD_NAME)
    assert after == before


def test_the_command_line_exit_codes(tree, tmp_path, capsys):
    xml = epsg_xml(tmp_path)
    log = put(tmp_path / "flight_log_53N.txt", NA167_NAV_LOG.encode())
    assert cli(tree, "--from", "epsg:32753", "--to", "epsg:32654",
               "--reason", REASON, "--epsg-xml", xml,
               "--flight-log", log) == hr.EXIT_REFUSED
    assert cli(tree, "--from", "epsg:32753", "--to",
               "epsg:32653", "--epsg-xml", xml,
               "--flight-log", log) == hr.EXIT_USAGE      # no reason
    assert cli(tree, "--from", "epsg:32753", "--to", "epsg:32653",
               "--reason", REASON, "--epsg-xml", xml) == hr.EXIT_USAGE
    assert cli(tree, "--from", "nonsense", "--to", "epsg:32653",
               "--reason", REASON) == hr.EXIT_USAGE
    assert cli(tree, "--undo", "--dry-run") == hr.EXIT_USAGE
    assert cli(tree, "--undo", "--from", "epsg:32753") == \
        hr.EXIT_USAGE
    assert cli(tree, "--undo") == hr.EXIT_REFUSED
    assert cli(tmp_path / "absent", "--undo") == hr.EXIT_USAGE
    assert cli(tree, "--bogus") == hr.EXIT_USAGE
    capsys.readouterr()


def test_the_reason_can_come_from_the_environment_by_name(tree, tmp_path,
                                                          monkeypatch):
    """ExportDeliverables.bat hands the reason on as --reason-env
    RS_EXPORT_RELABEL_REASON: the text never crosses a cmd command line,
    and arrives in the record exactly as set."""
    xml = epsg_xml(tmp_path)
    log = put(tmp_path / "flight_log_53N.txt", NA167_NAV_LOG.encode())
    common = ("--from", "epsg:32753", "--to", "epsg:32653", "--epsg-xml",
              xml, "--flight-log", log)
    hostile = 'owner: 100% "sure" & ^ !x! <a> | b'
    monkeypatch.setenv("RS_EXPORT_RELABEL_REASON", hostile)
    monkeypatch.setenv("RS_TEST_BLANK_REASON", "   ")
    monkeypatch.delenv("RS_TEST_UNSET_REASON", raising=False)
    before = snapshot(tree)
    # Unset, blank, not a name, or both forms at once: usage, nothing done.
    for name in ("RS_TEST_UNSET_REASON", "RS_TEST_BLANK_REASON", "A-B"):
        assert cli(tree, *common, "--reason-env", name) == hr.EXIT_USAGE
    assert cli(tree, *common, "--reason", REASON, "--reason-env",
               "RS_EXPORT_RELABEL_REASON") == hr.EXIT_USAGE
    assert cli(tree, "--undo", "--reason-env",
               "RS_EXPORT_RELABEL_REASON") == hr.EXIT_USAGE
    assert snapshot(tree) == before
    assert cli(tree, *common, "--reason-env",
               "RS_EXPORT_RELABEL_REASON") == hr.EXIT_OK
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    assert record["reason"] == hostile


# --------------------------------------------------------------------------
# Review 2026-10-03: each guard below was removable without failing a test,
# or missing. Every test here fails without the code it names.
# --------------------------------------------------------------------------

def test_the_sanction_is_the_tools_and_the_reason_is_the_folders(tree,
                                                                tmp_path):
    """The record of ANY dive carried "owner decision 2026-10-03: remedy
    (A) of ... [NA167 H2075]" as if it were that folder's own decision;
    the sanction covers the tool, and the reason says why this folder."""
    assert "sanctioned only through " + hr.TOOL in hr.SANCTION
    assert "why this folder was relabelled is the reason" in hr.SANCTION
    assert relabel(tree, tmp_path, reason="dive X, owner 2026-11-01")["ok"]
    record = json.loads((tree / hr.RECORD_NAME).read_text(encoding="utf-8"))
    note = hr.provenance(tree / hr.RECORD_NAME, record)
    assert '"dive X, owner 2026-11-01"' in note and hr.SANCTION in note


def test_a_sidecar_relabelled_without_its_las_is_blocked_by_the_oracle(
        tree, tmp_path):
    """The reviewer's case: the three sidecar labels of 048/las say 53N
    (byte-identical to what the tool writes), the LAS false northing still
    says 53S, and no record exists. Every sidecar check passed it, 0 BLOCK
    0 WARN; a LAS reader places the cloud by the LAS - at 84.3 S."""
    assert relabel(tree, tmp_path)["ok"]
    (tree / "048" / "las" / "NA167_H2075_048.las").write_bytes(las_bytes())
    (tree / hr.RECORD_NAME).unlink()
    result = oracle.verify_dir(tree / "048" / "las", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    assert not result["ok"]
    (said,) = [finding["message"] for _, finding in findings_of(result,
                                                               "BLOCK")
               if finding["code"] == "las-crs-mismatch"]
    assert "other hemisphere of the same UTM zone" in said
    assert "hemisphere_relabel" in said


def test_a_relabel_judges_the_las_as_it_will_be_written(tree, tmp_path):
    """Before writing, the oracle reads the LAS with its new false
    northing laid over it; otherwise every relabel of a LAS would refuse
    itself (the sidecar text says 53N, the bytes on disk still 53S)."""
    seen = []
    real = oracle.verify_export

    def spy(sidecar, preset=None, **kwargs):
        seen.append((sidecar.name, kwargs.get("rsinfo_text") is not None,
                     kwargs.get("model_patch")))
        return real(sidecar, preset, **kwargs)

    import unittest.mock
    with unittest.mock.patch.object(hr.eo, "verify_export", spy):
        assert relabel(tree, tmp_path)["ok"]
    before_writing = {name: patch for name, judged, patch in seen if judged}
    assert before_writing["NA167_H2075_048.las.rsInfo"] == (
        LAS_FALSE_NORTHING_AT, struct.pack("<d", 0.0))
    assert before_writing["NA167_H2075_048_dense.ply.rsInfo"] is None


def test_a_part_lost_after_the_relabel_is_blocked(tree, tmp_path):
    """A relabelled by-parts set that lost a part verified clean, and the
    publishers would have uploaded what was left, while the tool itself
    refused the same folder on the same record."""
    assert relabel(tree, tmp_path)["ok"]
    lost = tree / "048" / "obj" / "NA167_H2075_048_0000001.obj"
    lost.unlink()
    lost.with_name(lost.name + ".rsInfo").unlink()
    result = oracle.verify_dir(tree / "048" / "obj", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    assert not result["ok"]
    assert ("NA167_H2075_048_0000001.obj.rsInfo", "relabel-missing") in {
        (name, finding["code"])
        for name, finding in findings_of(result, "BLOCK")}
    # A folder that lost nothing is not blamed for another one's loss.
    assert oracle.verify_dir(tree / "048" / "ply", crs="epsg:32653",
                             nav_envelope=NA167_NAV)["ok"]
    assert not relabel(tree, tmp_path)["ok"]          # the tool agrees


def test_an_edited_relabelled_folder_is_not_already_relabelled(tree,
                                                               tmp_path):
    """The hash check of the "already relabelled" path: a sidecar edited
    with its labels intact, or one added with the target labels, is not
    the relabel the record describes."""
    assert relabel(tree, tmp_path)["ok"]
    sidecar = tree / "108" / "obj" / "NA167_H2075_108_0000000.obj.rsInfo"
    original = sidecar.read_bytes()
    sidecar.write_bytes(original.replace(b'authorComment=""',
                                         b'authorComment="x"'))
    edited = relabel(tree, tmp_path)
    assert not edited["ok"] and not edited.get("already")
    assert "NA167_H2075_108_0000000.obj.rsInfo" in edited["message"]
    sidecar.write_bytes(original)
    added = tree / "108" / "obj" / "NA167_H2075_108_0000001.obj"
    put(added, OBJ_BYTES)
    put(added.with_name(added.name + ".rsInfo"), original)
    grown = relabel(tree, tmp_path)
    assert not grown["ok"] and "NA167_H2075_108_0000001" in grown["message"]


def test_a_second_label_outside_the_three_is_refused(tree, tmp_path):
    """A sidecar that names the source code anywhere else would keep a
    stale 53S label after the relabel."""
    sidecar = tree / "048" / "fbx" / "NA167_H2075_048_0000000.fbx.rsInfo"
    sidecar.write_bytes(sidecar.read_bytes().replace(
        b'authorComment=""', b'authorComment="epsg:32753"'))
    before = snapshot(tree)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and "outside the three labels" in result[
        "message"]
    assert snapshot(tree) == before


def test_target_labels_that_differ_beyond_the_hemisphere_are_refused(
        tree, tmp_path):
    """assert_twin_labels on the relabel path itself, from both sources:
    a native sidecar whose WKT names another datum, and an epsg.xml whose
    32653 entry has another central meridian."""
    before = snapshot(tree)
    other = put(tmp_path / "native" / "m.obj.rsInfo", crlf(
        PROBE_OBJ_53N.replace("D_WGS_1984", "D_WGS_1972")))
    native = relabel(tree, tmp_path, labels_from=other)
    assert not native["ok"]
    assert "differ in more than the hemisphere" in native["message"]
    # The 32653 entry is the first: only its central meridian moves.
    assert EPSG_XML.index('id="32653"') < EPSG_XML.index(
        "Central_Meridian&quot;,135.0") < EPSG_XML.index('id="32753"')
    xml = put(tmp_path / "other_xml" / "epsg.xml", EPSG_XML.replace(
        "Central_Meridian&quot;,135.0", "Central_Meridian&quot;,136.0", 1)
        .encode("ascii"))
    from_xml = relabel(tree, tmp_path, epsg_xml=xml)
    assert not from_xml["ok"]
    assert "differ in more than the hemisphere" in from_xml["message"]
    assert snapshot(tree) == before


def test_a_las_whose_points_changed_after_the_relabel_is_blocked(tree,
                                                                 tmp_path):
    """Its false northing still says 53N, so only the record's hash shows
    it is not the file the relabel wrote."""
    assert relabel(tree, tmp_path)["ok"]
    cloud = tree / "048" / "las" / "NA167_H2075_048.las"
    data = bytearray(cloud.read_bytes())
    data[-1] ^= 0xFF
    cloud.write_bytes(bytes(data))
    result = oracle.verify_dir(tree / "048" / "las", crs="epsg:32653",
                               nav_envelope=NA167_NAV)
    messages = [finding["message"] for _, finding in
                findings_of(result, "BLOCK")
                if finding["code"] == "relabel-disagrees"]
    assert messages and "is not the file the relabel wrote" in messages[0]


# ---- files that cannot be read, and leftovers ---------------------------

@pytest.mark.parametrize("victim", ["sidecar", "las"])
def test_a_file_that_cannot_be_read_while_planning_is_a_refusal(
        tree, tmp_path, monkeypatch, capsys, victim):
    """A sidecar locked by another process (read while planning), or a LAS
    locked while it is hashed, escaped as a traceback - exit 1, which the
    CLI defines as a rollback to --undo - with no record for --undo."""
    before = snapshot(tree)
    log = put(tmp_path / "flight_log_53N.txt", NA167_NAV_LOG.encode())
    name = ("NA167_H2075_048_0000001.obj.rsInfo" if victim == "sidecar"
            else "NA167_H2075_048.las")

    def locked(path):
        return PermissionError(13, "Permission denied", str(path))

    if victim == "sidecar":
        real_read = hr.Path.read_bytes

        def read_bytes(path):
            if path.name == name:
                raise locked(path)
            return real_read(path)

        monkeypatch.setattr(hr.Path, "read_bytes", read_bytes)
    else:
        real_hash = hr.sha256_file

        def sha256_file(path, patch=None):
            if hr.Path(path).name == name:
                raise locked(path)
            return real_hash(path, patch)

        monkeypatch.setattr(hr, "sha256_file", sha256_file)
    result = relabel(tree, tmp_path)
    assert not result["ok"] and name in result["message"]
    assert "Nothing was changed" in result["message"]
    assert cli(tree, "--from", "epsg:32753", "--to", "epsg:32653",
               "--reason", REASON, "--epsg-xml", epsg_xml(tmp_path),
               "--flight-log", log) == hr.EXIT_REFUSED
    capsys.readouterr()
    monkeypatch.undo()
    after = snapshot(tree)
    after.pop("flight_log_53N.txt", None)
    assert after == before


def test_a_move_that_fails_leaves_no_temporary_behind(tree, tmp_path,
                                                      monkeypatch):
    """A read-only sidecar refused the move: the rollback said nothing was
    changed while its relabelled .relabel-tmp stayed in the folder."""
    before = snapshot(tree)
    real_replace = hr.os.replace

    def replace(source, target):
        if os.path.basename(target) == "NA167_H2075_048_0000001.obj.rsInfo":
            raise PermissionError(5, "Access is denied", str(source))
        return real_replace(source, target)

    monkeypatch.setattr(hr.os, "replace", replace)
    result = relabel(tree, tmp_path)
    monkeypatch.undo()
    assert not result["ok"] and "rolled back" in result["message"]
    assert "Nothing was changed" in result["message"]
    assert not result.get("rollback_failed")
    assert snapshot(tree) == before          # no record, no temporary
    assert relabel(tree, tmp_path)["ok"]


def test_a_temporary_that_cannot_be_removed_is_said_and_undone(
        tree, tmp_path, monkeypatch):
    """When even the temporary cannot go, the result does not say nothing
    was changed: it is exit 1 (run --undo), and --undo, with no record
    left, removes it."""
    before = snapshot(tree)
    real_replace, real_unlink = hr.os.replace, hr.Path.unlink
    target = "NA167_H2075_048_0000001.obj.rsInfo"

    def replace(source, destination):
        if os.path.basename(destination) == target:
            raise PermissionError(5, "Access is denied", str(source))
        return real_replace(source, destination)

    def unlink(path, missing_ok=False):
        if path.name == target + hr._TMP_SUFFIX:
            raise PermissionError(5, "Access is denied", str(path))
        return real_unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(hr.os, "replace", replace)
    monkeypatch.setattr(hr.Path, "unlink", unlink)
    result = relabel(tree, tmp_path)
    monkeypatch.undo()
    assert not result["ok"] and result["rollback_failed"]
    assert "Nothing was changed" not in result["message"]
    assert target + hr._TMP_SUFFIX in result["message"]
    assert "--undo" in result["message"]
    assert not (tree / hr.RECORD_NAME).exists()
    undone = hr.undo_directory(tree, when=WHEN)
    assert undone["ok"], undone["message"]
    assert undone["removed"] == ["048/obj/" + target + hr._TMP_SUFFIX]
    assert snapshot(tree) == before
    assert relabel(tree, tmp_path)["ok"]


@pytest.mark.parametrize("leftover", [
    hr.RECORD_NAME + hr._TMP_SUFFIX,                 # died in its first write
    "048/ply/NA167_H2075_048_dense.ply.rsInfo" + hr._TMP_SUFFIX,
])
def test_a_leftover_without_a_record_is_refused_then_undone(tree, tmp_path,
                                                            leftover):
    """The relabel refuses a folder holding this tool's leftover and points
    at --undo; --undo, which refused for want of a record, now removes it
    and the folder relabels again."""
    put(tree / leftover, b"half a run")
    before = snapshot(tree)
    refused = relabel(tree, tmp_path)
    assert not refused["ok"] and "--undo" in refused["message"]
    assert leftover.rsplit("/", 1)[-1] in refused["message"]
    assert snapshot(tree) == before
    undone = hr.undo_directory(tree, when=WHEN)
    assert undone["ok"], undone["message"]
    assert undone["removed"] == [leftover]
    assert not (tree / leftover).exists()
    assert relabel(tree, tmp_path)["ok"]


def test_a_leftover_beside_an_undone_record_is_undone_too(tree, tmp_path):
    assert relabel(tree, tmp_path)["ok"]
    assert hr.undo_directory(tree, when=WHEN)["ok"]
    stray = put(tree / "108" / "obj" / ("NA167_H2075_108_0000000.obj.rsInfo"
                                       + hr._TMP_SUFFIX), b"x")
    undone = hr.undo_directory(tree)
    assert undone["ok"] and undone["removed"] and not stray.exists()
    assert "already undone" in undone["message"]


def test_a_file_that_is_not_this_tools_temporary_is_left_alone(tree,
                                                               tmp_path):
    other = put(tree / "048" / "notes.relabel-tmp", b"someone else's")
    assert relabel(tree, tmp_path)["ok"]
    assert hr.undo_directory(tree, when=WHEN)["ok"]
    assert other.read_bytes() == b"someone else's"
