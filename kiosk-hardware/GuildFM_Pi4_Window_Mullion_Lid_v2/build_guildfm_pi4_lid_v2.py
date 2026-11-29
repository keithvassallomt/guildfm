"""GuildFM compact open-sided Pi 4 sandwich enclosure for the ~62 mm monitor recess.
Parametric source. Uses four long M2.5 screws through lid support tubes,
Pi 4 PCB, and threaded pilot holes in the base. All hardware low-voltage only.
"""
from pathlib import Path
import zipfile
import cadquery as cq
import numpy as np, cv2
from PIL import Image
from shapely.geometry import Polygon
from shapely.ops import unary_union
import trimesh
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle,Circle

OUT=Path(__file__).resolve().parent
for f in ['3MF','STL','STEP','Reference']:(OUT/f).mkdir(parents=True,exist_ok=True)
W,H=92.0,60.5 # H must be <62mm bottom strip, allowance for curves still needs test
BOT_T=2.6
BOARD_X,BOARD_Y=3.5,2.25
BOARD_W,BOARD_H=85.0,56.0
BOSS_H=6.0
PCB_THICKNESS=1.6
PCB_BOTTOM=BOT_T+BOSS_H
PCB_TOP=PCB_BOTTOM+PCB_THICKNESS
CASE_HEIGHT=31.5
COVER_T=2.6
TUBE_H=CASE_HEIGHT-COVER_T-PCB_TOP # 18.7
holes=[(BOARD_X+x,BOARD_Y+y) for x in (3.5,61.5) for y in (3.5,52.5)]

base=cq.Workplane('XY').box(W,H,BOT_T,centered=(False,False,False)).edges('|Z').fillet(2.8)
# Four board mounting pedestals with blind pilot holes for 4 x M2.5x30 mm screws.
for x,y in holes:
    base=base.union(cq.Workplane('XY').center(x,y).circle(3.35).extrude(BOSS_H).translate((0,0,BOT_T)))
    base=base.cut(cq.Workplane('XY').center(x,y).circle(1.04).extrude(7.6).translate((0,0,PCB_BOTTOM-7.6)))
# Low locating lips, below the PCB, rather than walls that would obstruct sockets.
# Open around ALL external ports: USB-C, micro HDMI, USB, LAN, microSD.
for x0,x1 in ((15,35),(77,88)):
    base=base.union(cq.Workplane('XY').box(x1-x0,1.5,2.4,centered=(False,False,False)).translate((x0,H-1.5,BOT_T)))

lid=cq.Workplane('XY').box(W,H,COVER_T,centered=(False,False,False)).edges('|Z').fillet(2.8)
# Four integral tubes. During printing, outside face sits on the bed, tubes point up;
# in assembled orientation tubes point down, seating on PCB near mounting holes.
for x,y in holes:
    lid=lid.union(cq.Workplane('XY').center(x,y).circle(2.7).extrude(TUBE_H).translate((0,0,COVER_T)))
# Building + radio silhouette derived directly from the original GuildFM SVG.
# IMPORTANT V2 MODIFICATION: Preserve the original seven window shapes as solid
# material, connected to the lid by slender vertical bridges (mullions) reaching
# up to the roofline. Without bridges, those islands would float in an open hole.
# Keeping these bridges at >=1.6mm wide is robust with a standard 0.4mm nozzle.
from shapely.geometry import box as polygon_box
logo=Image.open(OUT/'Reference'/'guildfm-logo-preview.png').convert('RGBA')
mask=(np.array(logo)[:,:,3]>120).astype(np.uint8)*255
mask[304:,:]=0                       # Exclude the GuildFM text from the lid vent.
contours,hierarchy=cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
scale=62.0/545.0

def contour_poly(contour, eps=0.5):
    p=cv2.approxPolyDP(contour,eps,True).reshape(-1,2)
    points=[(46+(float(xx)-321.5)*scale,30.25+(152-float(yy))*scale) for xx,yy in p]
    return Polygon(points).buffer(0)

outside=[]
windows=[]
for idx,contour in enumerate(contours):
    area=cv2.contourArea(contour)
    if area < 350: continue
    p=contour_poly(contour)
    if p.is_empty or p.area<1: continue
    parent=hierarchy[0][idx][3]
    if parent==-1:
        outside.append(p)
    elif cv2.contourArea(contours[parent])>10000:
        # The inner transparent features in the building illustration are the windows.
        windows.append(p)

large=[p for p in outside if p.area>145]
small=[p for p in outside if p.area<=145]
j=unary_union([p.buffer(.8) for p in large]).buffer(-.8)
shapes=list(j.geoms) if hasattr(j,'geoms') else [j]
shapes+=small
window_bridge_width=1.6
cut_shapes=[]
for p in shapes:
    attached=[]
    if p.area>145:
        for w in windows:
            if p.contains(w.representative_point()):
                cx=w.centroid.x
                # Vertical stem runs from the window up to/through the roofline.
                # Window retains the exact logo shape, including its sloping sides.
                stem=polygon_box(cx-window_bridge_width/2, w.bounds[1]-0.2,
                                 cx+window_bridge_width/2,p.bounds[3]+1.5)
                attached.extend([w.buffer(0.03),stem])
    # The solid window and its roof-connected stem are subtracted from the hole shape,
    # which preserves a single-piece, printable lid without floating material.
    cutter=p.difference(unary_union(attached)).buffer(0) if attached else p
    pieces=list(cutter.geoms) if hasattr(cutter,'geoms') else [cutter]
    for part in pieces:
        if not isinstance(part,Polygon) or part.area<0.6: continue
        # No interior loops are allowed (they'd produce disconnected islands).
        assert not part.interiors, ('Disconnected window or stem', len(part.interiors))
        cut_shapes.append(part)
        vertices=list(part.simplify(0.04,preserve_topology=True).exterior.coords)[:-1]
        lid=lid.cut(cq.Workplane('XY').polyline(vertices).close().extrude(COVER_T+.6).translate((0,0,-.3)))
# Supplemental vent holes; positioned away from the screw tubes.
slots=[(20,8.5),(35,8.5),(82,8.5),(20,52.5),(35,52.5),(82,52.5)]
for x,y in slots:
    lid=lid.cut(cq.Workplane('XY').center(x,y).slot2D(8.6,2.4,0).extrude(COVER_T+.7).translate((0,0,-.3)))
# Through screw bores in the entire cover and its pillars.
for x,y in holes:
    lid=lid.cut(cq.Workplane('XY').center(x,y).circle(1.40).extrude(COVER_T+TUBE_H+1).translate((0,0,-.4)))
# 2.7mm clearance hole for M2.5 screw; minimum tube wall=1.3mm.

for name,obj in [('guildfm_pi4_compact_base',base),('guildfm_pi4_compact_cover',lid)]:
    cq.exporters.export(obj,str(OUT/'STEP'/f'{name}.step'))
    cq.exporters.export(obj,str(OUT/'STL'/f'{name}.stl'),tolerance=.035,angularTolerance=.12)
    mesh=trimesh.load_mesh(str(OUT/'STL'/f'{name}.stl'))
    assert mesh.is_watertight and len(mesh.split())==1, (name,mesh.is_watertight,len(mesh.split()))
    (OUT/'3MF'/f'{name}.3mf').write_bytes(mesh.export(file_type='3mf'))
    print(name,'bbox',mesh.extents,'watertight?',mesh.is_watertight,'volume',mesh.volume,'faces',len(mesh.faces))
    assert all(mesh.extents[:2]<180)

from matplotlib.patches import FancyBboxPatch
fig,axs=plt.subplots(1,2,figsize=(13,5.5),facecolor='#141b22')
for ax in axs:
    ax.set_facecolor('#1b2630'); ax.set_aspect('equal')
    ax.set_xlim(-5,W+5);ax.set_ylim(-6,H+8)
    for spine in ax.spines.values():spine.set_color('#51616c')
    ax.tick_params(colors='#bbc8d5')
    ax.add_patch(FancyBboxPatch((0,0),W,H,boxstyle='round,pad=0,rounding_size=2.8',fill=False,edgecolor='#e3e8eb',lw=2))
axs[0].set_title('Base: bare Pi 4 mounting',color='white',pad=15,fontsize=14)
axs[1].set_title('Cover: GuildFM cut-through vent',color='white',pad=15,fontsize=14)
axs[0].add_patch(Rectangle((BOARD_X,BOARD_Y),85,56,facecolor='#318a59',edgecolor='#7ff8b0',alpha=.42,lw=2))
for x,y in holes:
    axs[0].add_patch(Circle((x,y),3.35,facecolor='#ffac51',alpha=.9))
    axs[0].add_patch(Circle((x,y),1.04,facecolor='#141b22'))
    axs[1].add_patch(Circle((x,y),2.7,edgecolor='#6db5ed',fill=False,lw=2))
    axs[1].add_patch(Circle((x,y),1.4,edgecolor='#6db5ed',fill=False,lw=1))
for p in cut_shapes:
    if isinstance(p,Polygon) and p.area>1:axs[1].fill(*p.exterior.xy,color='#ff9447',alpha=.98)
for w in windows:
    axs[1].plot(*w.exterior.xy,color='#fff2b7',linewidth=.8)
for x,y in slots:axs[1].plot([x-3.1,x+3.1],[y,y],lw=5,color='#ffb369',solid_capstyle='round')
axs[0].text(W/2,-4.0,'POWER + micro-HDMI + AUDIO',ha='center',va='center',fontsize=9,color='#ffb869')
axs[0].text(W+2,H/2,'USB / ETHERNET',ha='center',va='center',rotation=90,fontsize=9,color='#ffb869')
fig.text(.5,.02,'92 × 60.5 × 31.5 mm assembled  |  4 × M2.5 × 30 mm through-screws  |  source: user SVG',ha='center',fontsize=11,color='#c7d1dc')
fig.tight_layout(rect=[0,.07,1,.91],w_pad=2.0)
fig.savefig(OUT/'Reference'/'compact_case_plan.png',dpi=190,facecolor=fig.get_facecolor())
plt.close(fig)

# Build a manufacturing-relevant section illustration.
fig,ax=plt.subplots(figsize=(10,3.5),facecolor='#111b24')
ax.set_facecolor('#111b24')
parts=[('Monitor rear',0,25,'#4d5c6b'),('Case floor',25,BOT_T,'#b8c4d2'),('PCB spacer',25+BOT_T,BOSS_H,'#ff9e48'),('Pi PCB',25+PCB_BOTTOM,1.6,'#44ae72'),('Cover spacer',25+PCB_TOP,TUBE_H,'#ff9e48'),('Case cover',25+CASE_HEIGHT-COVER_T,COVER_T,'#b8c4d2')]
for label,y,height,col in parts:
    ax.add_patch(Rectangle((12,y),50,height,facecolor=col,edgecolor='#101921'))
    ax.text(64,y+height/2,label,color='white',fontsize=12,va='center')
ax.plot([26,26],[25+2,25+CASE_HEIGHT-2],color='#111923',lw=6)
ax.text(15,56.5,'M2.5 × 30',color='#ffb86a',fontsize=11)
ax.set_ylim(0,65); ax.set_xlim(0,108); ax.axis('off')
fig.savefig(OUT/'Reference'/'compact_side_section.png',dpi=185,facecolor=fig.get_facecolor(),bbox_inches='tight')
plt.close(fig)

# Original logo and its raster preview are distributed in Reference/
# Running this script in place regenerates the files in this directory.
readme=f'''# GuildFM compact Pi 4 enclosure V2 — window-mullion lid; base unchanged

**Fit-test design**: the bare Raspberry Pi 4B mounts into a slim 92 × 60.5 × 31.5 mm open-sided sandwich enclosure.
This matches the monitor's approximately 62 mm rear strip in one dimension, with ~1.5 mm nominal margin. It has **not been test-fitted** against the monitor's curves, ventilation or cables.

## Included
- `3MF/`: base and cover, standard 3MF mesh files, no slicer settings
- `STL/` and `STEP/`: alternate mesh and editable CAD model formats
- `build_guildfm_pi4_compact.py`: editable parametric CadQuery source
- `Reference/`: layout sketch, cross-section and original GuildFM vector logo

## Critical mounting dimensions
- Pi 4 board: 85 × 56 mm, mounting holes at 58 × 49 mm, Ø2.7 mm (official mechanical drawing)
- Bottom printed plate 2.6 mm; board standoffs 6 mm; board thickness assumed 1.6 mm
- 18.7 mm high tubular supports integral with removable cover
- Overall assembled height 31.5 mm, or approximately 56.5 mm from monitor front if attached to 25 mm-thick rear section
- Cover ventilation is a **building silhouette traced from your SVG**, not the Raspberry Pi logo. The ten solid windows are retained, connected to the lid by 1.6 mm wide vertical mullions reaching the roofline. The rest of the silhouette remains an open vent.

## Hardware — IMPORTANT
- **4 × M2.5 × 30 mm screws**, with a suitable head to rest securely on the cover's Ø2.8 mm clearance holes.
- The screws pass from outside of the lid through its integrated support tubes, through the Pi's holes and into 2.08 mm blind pilot holes in the printed base.
- You may need to slightly adjust pilot-hole diameter for your PLA and actual screws. Tighten gently; do not crush PCB or strip plastic threads.
- Fasten it while unpowered and inspect the PCB spacing before plugging anything in.

## Print
- Bambu Lab A1 Mini, PLA matte, 0.2 mm layer height, 3 walls, 15–20% infill.
- **Base**: outside/flat bottom on bed, four short standoffs facing up.
- **Cover**: outside flat face on bed, four tall tubes pointing up.
- Neither should require supports if sliced in that orientation. Always inspect Preview.

## Safety & final fit
- The enclosure sides are deliberately open for **micro HDMI, USB-C power, USB/Ethernet and microSD access**.
- **Keep clear of monitor vents, exposed mains and the four VESA mount holes.** Do not mount directly on vents or interfere with monitor connections.
- A 60.5 mm footprint does not guarantee a fit where the monitor's curved rear edges reduce the usable width; check physical fit before applying tape.
- Its 31.5 mm thickness is calculated for a bare Pi 4 with stock connectors. A tall heatsink, HAT, fan or unusual plugs may require a redesign.
- Track Pi temperature after final installation; PLA is not suitable for contact with hot components.
- The Pi case alone is provided. The power-strip mount is deliberately a separate project and is not included.

Official reference: Raspberry Pi 4 Model B datasheet, Section 3, mechanical specifications.
'''
(OUT/'README.md').write_text(readme)
zip_path=Path('/mnt/data/GuildFM_Pi4_Window_Mullion_Lid_v2.zip')
with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=8) as z:
    for f in OUT.rglob('*'):
        if f.is_file():z.write(f,f.relative_to(OUT))
print('PACKAGE',zip_path, zip_path.stat().st_size)
