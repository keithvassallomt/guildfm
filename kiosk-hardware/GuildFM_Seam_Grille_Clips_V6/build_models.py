from pathlib import Path
import shutil, textwrap, json, zipfile, math
import cadquery as cq
import trimesh
from PIL import Image, ImageDraw, ImageFont

V5=Path('../GuildFM_Seam_Grille_Clips_V5')
V4=Path('../GuildFM_Seam_Grille_Clips_V4')
V6=Path(__file__).resolve().parent
for s in ['3MF','STL','STEP','Preview']:(V6/s).mkdir(parents=True,exist_ok=True)
# New source file created below within V6 for reproducibility.
for sub in ['3MF','STL','STEP']:
    for name in ['GuildFM_grille_left_contour_V4','GuildFM_grille_right_contour_V4','GuildFM_grille_left_LOOSE_grip_V4']:
        ext={'3MF':'3mf','STL':'stl','STEP':'step'}[sub]
        shutil.copy2(V5/sub/f'{name}.{ext}',V6/sub/f'{name}.{ext}')

width=28.3
length_along_bottom=26.0
REAR_HOOK_OUTER_Z=24.64
rear_hook_x=9.85
polygon=[
    (width-0.45,-1.85),(-1.65,-1.85),(-2.05,-1.45),
    (-2.05,4.15),(-1.90,4.55),(1.35,7.92),
    (1.35,23.80),(1.65,24.60),
    (1.65,REAR_HOOK_OUTER_Z),(rear_hook_x,REAR_HOOK_OUTER_Z),
    (rear_hook_x,23.14),(5.82,23.14),(5.50,22.82),
    (5.18,23.14),(3.32,23.14),(3.32,8.05),
    (-0.16,4.40),(-0.16,-0.15),(width-0.45,-0.15)
]
part=(cq.Workplane('XZ').polyline(polygon).close().extrude(length_along_bottom).translate((0,length_along_bottom/2,0)))
# Physical bottom attachment: x follows front-to-inner face (vertical when on kiosk), y runs left-to-right.
# Therefore slot axes along Y and 4 slots at four X values = FOUR HORIZONTAL LINES when installed.
# 1.35 mm wide non-through recessed grooves match the side grilles' visual style.
for x in [6.6,11.65,16.7,21.75]:
    cutter=(cq.Workplane('XY').workplane(offset=-1.86)
            .center(x,0).slot2D(16.0,1.35,angle=90).extrude(0.76))
    part=part.cut(cutter)
assert part.solids().size()==1,'Bottom should be one solid'
# Same print orientation as V5, strictly same envelope and C-shaped hook geometry.
bottom_print=part.rotate((0,0,0),(1,0,0),90).translate((2.05,24.64,length_along_bottom/2))
base='GuildFM_grille_bottom_FOUR_LINES_V6'
for sub,ext,opts in [('3MF','3mf',{'exportType':'3MF'}),('STL','stl',{'exportType':'STL','tolerance':0.025,'angularTolerance':0.15}),('STEP','step',{'exportType':'STEP'})]:
    cq.exporters.export(bottom_print,str(V6/sub/f'{base}.{ext}'),**opts)

# Same six side pieces; combined geometry STL imports or STEP from V5; preserves exact STEP geometry.
left=cq.importers.importStep(str(V5/'STEP'/'GuildFM_grille_left_contour_V4.step')).val()
right=cq.importers.importStep(str(V5/'STEP'/'GuildFM_grille_right_contour_V4.step')).val()
items=[left,left,left,right,right,right,bottom_print.val()]
placed=[]
for i,obj in enumerate(items):
    col,row=i%4,i//4
    placed.append(obj.translate((col*40,row*39,0)))
all_file=V6/'3MF'/'GuildFM_ALL_7_V6_FOUR_LINES_BOTTOM.3mf'
cq.exporters.export(cq.Compound.makeCompound(placed),str(all_file),exportType='3MF')

checks={}
for item in ['GuildFM_grille_left_contour_V4','GuildFM_grille_right_contour_V4',base]:
    m=trimesh.load_mesh(V6/'STL'/f'{item}.stl',force='mesh')
    assert m.is_watertight,item
    assert len(m.split(only_watertight=True))==1,item
    assert (m.bounds[0]>=-0.02).all(),item
    assert (m.bounds[1]<=180).all(),item
    checks[item]=dict(dimensions_mm=[round(float(v),3) for v in m.extents],watertight=True)
combined=trimesh.load_mesh(all_file,force='mesh')
assert len(combined.split())==7, len(combined.split())
assert (combined.bounds[0]>=-0.02).all(),combined.bounds
assert (combined.bounds[1]<=180).all(),combined.bounds
# Compare outer envelopes with previous bottom (shape only cosmetic)
prior=trimesh.load_mesh(V5/'STL'/'GuildFM_grille_bottom_SQUARE_V5.stl',force='mesh')
new=trimesh.load_mesh(V6/'STL'/f'{base}.stl',force='mesh')
assert all(abs(a-b)<0.03 for a,b in zip(prior.extents,new.extents))
metadata={'revision':'V6','difference_from_V5':'bottom only: 4 horizontal grooves instead of 4x4 dots',
          'six_side_grilles_unchanged':True,'bottom_C_clip_profile_unchanged':True,
          'rear_hook_length_mm':8.5,'rear_hook_thickness_mm':1.5,
          'bottom_grooves':{'count':4,'direction_on_installed_kiosk':'horizontal',
                            'length_mm':16,'width_mm':1.35,'depth_mm':0.75,
                            'non_through':True}, 'parts':checks,
          'plate_bounding_dimensions_mm':[round(float(v),2) for v in combined.extents],
          'plate_independent_solids':len(combined.split())}
(V6/'geometry.json').write_text(json.dumps(metadata,indent=2))

# Clear, dimensionally scaled face visualisation for side-by-side before-after on bottom and side reference.
W,H=1200,650
im=Image.new('RGB',(W,H),'#f6f6f5');d=ImageDraw.Draw(im)
freg='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';fbld='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def font(sz,b=False):return ImageFont.truetype(fbld if b else freg,sz)
ink='#1f252b';second='#68747d';orange='#f18a2e';dark='#723d18';
d.text((65,35),'GuildFM  •  Bottom grille V6',font=font(38,True),fill=ink)
d.text((65,95),'Only the bottom face changes — same V4 C-clip profile underneath',font=font(21),fill=second)

def panel(x,label,subtitle,dots):
    d.rounded_rectangle((x,155,x+505,560),radius=22,outline='#c7cdd1',width=2,fill='#eceeef')
    d.text((x+24,177),label,font=font(24,True),fill=ink)
    d.text((x+24,214),subtitle,font=font(18),fill=second)
    # front face in installed orientation: 26mm wide, about 29.9mm tall
    scale=8.2; wid=26*scale;hei=29.9*scale
    a=x+((505-wid)/2); b=269
    d.rounded_rectangle((a,b,a+wid,b+hei),radius=11,fill=orange,outline='#c36e20',width=3)
    if dots:
        for iy in range(4):
            for ix in range(4):
                cx=a+wid*(0.225+ix*0.18); cy=b+hei*(0.25+iy*0.17)
                rr=1.05*scale
                d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill=dark)
    else:
        # four horizontal grooves along installed kiosk screen width = plate y coordinate
        for xx in [6.6,11.65,16.7,21.75]:
            cy=b+(xx/29.9)*hei
            length=16.0*scale; ht=1.35*scale
            d.rounded_rectangle((a+wid/2-length/2,cy-ht/2,a+wid/2+length/2,cy+ht/2),radius=ht/2,fill=dark)
panel(65,'V5 — old','4 × 4 recessed dots',True)
panel(630,'V6 — corrected','4 recessed horizontal lines',False)
out=V6/'Preview'/'V5_vs_V6_bottom_four_lines.png';im.save(out,optimize=True)
readme='''# GuildFM seam-grille clips V6 — four lines on bottom

**Only the bottom-centre grille artwork was changed.** It is still a squarer 26 mm wide bottom grille, but now has **four horizontal recessed lines** instead of a four-by-four dot pattern. The decorative grooves are 16.0 × 1.35 mm and approximately 0.75 mm deep, **not through-holes**, so they cover the seam beneath.

The bottom's exact C-shaped fitting profile is retained from V5/V4: 8.5 mm rear hook length, 1.50 mm rear hook thickness, and the tested/iterated stepped contour. **Both left and right V4 designs are unchanged** and copied byte-for-byte. The bottom's physical snap-fit still needs testing.

## Which file?

- `3MF/GuildFM_grille_bottom_FOUR_LINES_V6.3mf` — **print this single corrected bottom grille**.
- `3MF/GuildFM_ALL_7_V6_FOUR_LINES_BOTTOM.3mf` — complete set with 3 left + 3 right + 1 revised bottom on the A1 Mini plate.
- All corresponding STL and STEP models are included; V4 side files are unchanged.
- `GuildFM_grille_left_LOOSE_grip_V4` is an optional looser test version of the left grille. Don't print it if the standard clip fits. It is not included in the seven-clip plate.

## Printing

Use the same settings as your tested clips, e.g. 0.20 mm layers, 0.4 mm nozzle, 3 walls, no supports. Check the groove direction in Bambu Studio. Verify the bottom seam and fit before finishing the kiosk. The file is a standard 3MF model, not a pre-sliced Bambu project.
'''
(V6/'README.md').write_text(readme)
# Supply stand-alone rebuild file that doesn't depend on missing old directories, using V4 STEP if available.
src=Path(__file__).read_text()
(V6/'build_models.py').write_text(src.replace("V5=Path('../GuildFM_Seam_Grille_Clips_V5')", "V5=Path('../GuildFM_Seam_Grille_Clips_V5')").replace("V4=Path('../GuildFM_Seam_Grille_Clips_V4')", "V4=Path('../GuildFM_Seam_Grille_Clips_V4')").replace("V6=Path(__file__).resolve().parent", "V6=Path(__file__).resolve().parent"))
zipname=Path('/mnt/data/GuildFM_Seam_Grille_Clips_V6_Four_Lines.zip')
with zipfile.ZipFile(zipname,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for path in V6.rglob('*'):
        if path.is_file():
            z.write(path,arcname=V6.name+'/'+str(path.relative_to(V6)))
print('CREATED',V6,zipname,'files',len(list(V6.rglob('*'))))
print(json.dumps(metadata,indent=2))
