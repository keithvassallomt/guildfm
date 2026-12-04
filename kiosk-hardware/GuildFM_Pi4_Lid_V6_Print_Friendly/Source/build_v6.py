from pathlib import Path
import cadquery as cq, trimesh, numpy as np, cv2, os, zipfile, shutil, time
from PIL import Image
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
from shapely.affinity import scale as flip
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPLPoly, FancyBboxPatch

root=Path('/mnt/data/pi_lid_v6_work')
out=Path('/mnt/data/GuildFM_Pi4_Lid_V6_Printable_Texture')
for sub in ('3MF','STL','STEP','Reference','Source'):(out/sub).mkdir(parents=True,exist_ok=True)
source=root/'source_assets'/'guildfm_pi4_lid_v4_solid_building_open_windows.step'
preview=root/'source_assets'/'guildfm-logo-preview.png'
print('reading v4 STEP', flush=True)
lid=cq.importers.importStep(str(source))
img=np.array(Image.open(preview).convert('RGBA'))
mask=(img[:,:,3]>120).astype(np.uint8)*255
mask[304:,:]=0
contours,hierarchy=cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
sc=62.0/545.0
def poly(c):
 p=cv2.approxPolyDP(c,.5,True).reshape(-1,2)
 return Polygon([(46-(float(x)-321.5)*sc, 30.25+(152-float(y))*sc) for x,y in p]).buffer(0)
facades=[]; windows=[]
for i,c in enumerate(contours):
 if cv2.contourArea(c)<350:continue
 p=poly(c)
 if p.is_empty or p.area<1:continue
 par=hierarchy[0][i][3]
 if par==-1 and p.area>145:facades.append(p)
 elif par!=-1 and cv2.contourArea(contours[par])>10000: windows.append(p)
assert len(facades)==2 and len(windows)==10
# Deep recessed logo gave large unsupported 'floating' areas at Z=.48 in original V5.
# Add fine continuous raised hatch ribs to the recessed silhouette from the build plate,
# so no logo-wide roof is created in mid-air. Grooves between ribs are ~0.95mm.
region=unary_union([p.buffer(-.14) for p in facades]).difference(unary_union([w.buffer(.15) for w in windows]))
PITCH=1.35
RIB_WIDTH=.72
DEPTH=.48
SLOPE=.67
LENGTH=150
ribs=[]
for ofs in np.arange(-55,85,PITCH):
 line=LineString([(46-LENGTH/2,ofs-SLOPE*LENGTH/2),(46+LENGTH/2,ofs+SLOPE*LENGTH/2)])
 s=line.buffer(RIB_WIDTH/2,cap_style=2).intersection(region)
 for geom in (list(s.geoms) if hasattr(s,'geoms') else [s]):
  if not isinstance(geom,Polygon) or geom.area<.2:continue
  g=geom.simplify(.03,preserve_topology=True)
  if g.area>.2:ribs.append(g)
print('ribs',len(ribs),'area',sum(p.area for p in ribs),flush=True)
assert ribs
cutters=[]
for p in ribs:
 v=list(p.exterior.coords)[:-1]
 try:
  # Join to solid structure above recess at z>.48 while foot lies at printbed z=0.
  obj=cq.Workplane('XY').polyline(v).close().extrude(DEPTH+.12).val()
  cutters.append(obj)
 except Exception as e: print('bad polygon',e)
print('building compound and fusing',flush=True)
t=time.time()
compound=cq.Compound.makeCompound(cutters)
lid=lid.union(compound)
print('fused in',round(time.time()-t,1),'s',flush=True)
name='GuildFM_Pi4_Lid_V6_Supported_Hatch_Windows_Open'
step=out/'STEP'/f'{name}.step'
stl=out/'STL'/f'{name}.stl'
mf=out/'3MF'/f'{name}.3mf'
cq.exporters.export(lid,str(step))
cq.exporters.export(lid,str(stl),tolerance=.025,angularTolerance=.1)
m=trimesh.load_mesh(str(stl))
print('RESULT', 'bounds',m.bounds,'watertight',m.is_watertight,'bodies',len(m.split()),'euler',m.euler_number,'faces',len(m.faces),'volume',m.volume,flush=True)
assert m.is_watertight and len(m.split())==1
assert np.allclose(m.extents,[92,60.5,21.3],atol=.06), m.extents
mf.write_bytes(m.export(file_type='3mf'))
shutil.copy2(mf,out/'Pi4_lid_V6_print_friendly.3mf')
# Preview: accurate silhouette from polygons with hatch ribs
fig,ax=plt.subplots(figsize=(10,7),facecolor='#eeeeee')
ax.set_aspect('equal');ax.set_xlim(-4,96);ax.set_ylim(-6,66.5)
ax.add_patch(FancyBboxPatch((0,0),92,60.5,boxstyle='round,pad=0,rounding_size=3',facecolor='#242b33',edgecolor='#121820',lw=2))
for p in facades:
 q=flip(p,xfact=-1,yfact=1,origin=(46,30.25))
 ax.add_patch(MPLPoly(np.asarray(q.exterior.coords),facecolor='#53606c',edgecolor='#eb8b38',lw=.5))
for r in ribs:
 q=flip(r,xfact=-1,yfact=1,origin=(46,30.25))
 ax.add_patch(MPLPoly(np.asarray(q.exterior.coords),facecolor='#a4b5c0',edgecolor='none'))
for w in windows:
 q=flip(w,xfact=-1,yfact=1,origin=(46,30.25))
 ax.add_patch(MPLPoly(np.asarray(q.exterior.coords),facecolor='#10141b',edgecolor='#d7e0e6',lw=.5))
for x,y in [(20,8.5),(35,8.5),(82,8.5),(20,52.5),(35,52.5),(82,52.5)]:
 ax.plot(92-x,y,marker='_',markersize=16,markeredgewidth=3,color='#bac4d1')
for x in (7,65):
 for y in (5.75,54.75):
  ax.add_patch(plt.Circle((92-x,y),radius=2.7,fc='#2a3440',ec='#c8d0d7',lw=1))
  ax.add_patch(plt.Circle((92-x,y),radius=1.4,fc='#10151c',ec='#c8d0d7',lw=.5))
ax.set_xticks([]);ax.set_yticks([])
for spine in ax.spines.values():spine.set_visible(False)
fig.suptitle('GuildFM Pi lid V6 — exterior face',weight='bold',fontsize=17)
ax.set_title('Raised fine hatching inside the 0.48 mm recessed walls • windows remain open',fontsize=11)
fig.savefig(out/'Reference'/'V6_exterior_preview.png',dpi=170,bbox_inches='tight',facecolor=fig.get_facecolor());plt.close(fig)

readme='''# GuildFM Pi 4 lid V6 — print-friendlier building texture

## Why V5 triggered Bambu Studio's floating-region warning
The V5 building was recessed 0.48 mm from the bottom-facing surface and had an additional 0.28 mm of grooves. Slicing with the decorative side against the build plate starts substantial areas of building **above the build plate without underlying filament**. Watertight geometry alone did not make the model printable.

## V6 design
- Same lid perimeter **92 × 60.5 mm** and same mounting boss pattern and overall height (21.3 mm), from original V4 geometry.
- **Building background still recessed 0.48 mm** below the surrounding exterior face.
- The textured diagonal lines are now narrow **raised ribs** inside that recess; they run from the build-plate surface into the solid lid, supporting the recessed areas and leaving about **0.63 mm-wide grooves between ribs**. Pitch **1.35 mm**, rib width **0.72 mm**.
- **10 windows/door openings remain through-holes**. Radio mast remains recessed.
- No separate floating window islands or added mullions.
- Original base remains unchanged.

## Printing
- Place **outside decorative face DOWN**, screw standoffs upwards.
- PLA Matte, 0.20 mm layers, 3 walls, 15% infill. No supports if Bambu Studio preview clears the warning.
- **Important:** The slicer still needs to check this model. A watertight and self-connected mesh does not guarantee that Bambu Studio's specific floating-region detector will pass. If it warns again, do not print; inspect the highlighted layer/position.
- Print a small test or inspect all early layers before printing the complete lid.

## Original source
Built from the original approved V4 STEP and logo image. The v5 unsupported grooved underside was replaced with supportive raised hatch ribs inside the same 0.48 mm recess.
'''
(out/'README.md').write_text(readme)
shutil.copy2(Path(__file__),out/'Source'/'build_v6.py')
shutil.copy2(preview,out/'Source'/'guildfm-logo-preview.png')
shutil.copy2(source,out/'Source'/'v4_lid_source.step')
zpath=Path('/mnt/data/GuildFM_Pi4_Lid_V6_Print_Friendly.zip')
with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=7) as z:
 for p in sorted(out.rglob('*')):
  if p.is_file():z.write(p,p.relative_to(out))
print('Done',zpath, zpath.stat().st_size,flush=True)
