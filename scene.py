import bpy, json, math, sys, random
from mathutils import Vector
J=json.load(open("meta.json")); meta=J["frames"]; OTHER=J["other"]
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene
def mat(n,c,r=.6):
    m=bpy.data.materials.new(n); m.use_nodes=True; b=m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value=(*c,1); b.inputs["Roughness"].default_value=r; return m
def check(n,c1,c2,s):
    m=mat(n,c1); nt=m.node_tree; t=nt.nodes.new("ShaderNodeTexChecker"); tc=nt.nodes.new("ShaderNodeTexCoord")
    t.inputs["Color1"].default_value=(*c1,1); t.inputs["Color2"].default_value=(*c2,1); t.inputs["Scale"].default_value=s
    nt.links.new(tc.outputs["Object"],t.inputs["Vector"]); nt.links.new(t.outputs["Color"],nt.nodes["Principled BSDF"].inputs["Base Color"]); return m
BLACK=mat("k",(.005,.005,.005),.9)
def done(o,m,p=None):
    o.data.materials.append(m)
    for f in o.data.polygons: f.use_smooth=True
    if p: o.parent=p
    return o
def ball(loc,s,m,p=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,location=loc); o=bpy.context.object; o.scale=s; return done(o,m,p)
def box(loc,s,m,p=None,rz=(0,0,0),bev=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc,rotation=rz); o=bpy.context.object; o.scale=s; o.data.materials.append(m)
    if p:o.parent=p
    if bev: o.modifiers.new("b","BEVEL").width=bev
    return o
def tube(a,b,r,m,p=None):
    a,b=Vector(a),Vector(b); d=b-a
    bpy.ops.mesh.primitive_cylinder_add(vertices=20,radius=r,depth=d.length,location=(a+b)/2); o=bpy.context.object
    o.rotation_mode="QUATERNION"; o.rotation_quaternion=d.to_track_quat("Z","Y"); return done(o,m,p)
def person(name,x,h,skin,cloth,woman):
    root=bpy.data.objects.new(name,None); sc.collection.objects.link(root); root.location=(x,0,0)
    for s in (-1,1):
        tube((s*.17,0,0),(s*.17,0,.7),.11,mat("l",(.03,.04,.09)),root); ball((s*.17,-.06,.06),(.14,.2,.08),BLACK,root)
    ball((0,0,1.15),(.44,.34,.62),cloth,root)
    head=bpy.data.objects.new(name+"h",None); sc.collection.objects.link(head); head.parent=root; head.location=(0,0,h)
    ball((0,0,0),(.5,.48,.48),skin,head)
    def onface(dx,dz): return (dx,-.48*math.sqrt(max(0,1-(dx/.5)**2-(dz/.48)**2))-.004,dz)
    eyes=[ball(onface(s*.17,.07),(.062,.03,.08),BLACK,head) for s in (-1,1)]
    brows=[box(onface(s*.17,.21),(.17,.03,.025),BLACK,head) for s in (-1,1)]
    mouth=box(onface(0,-.17),(.24,.05,.05),BLACK,head,bev=.015)
    if woman:
        ball((0,.07,.05),(.54,.48,.5),BLACK,head); ball((0,.42,-.12),(.22,.2,.22),BLACK,head)
        ball(onface(0,.3),(.025,.015,.025),mat("bindi",(.5,0,0)),head)
    else:
        for i in range(-3,4):
            tube((i*.1,-.05,.40),(i*.13,-.1,.60-abs(i)*.02),.035,BLACK,head)
    arms={}
    for s in (-1,1):
        piv=bpy.data.objects.new("a",None); sc.collection.objects.link(piv); piv.parent=root; piv.location=(s*.36,0,1.5)
        tube((0,0,0),(s*.25,0,-.55),.09,cloth,piv); ball((s*.27,0,-.6),(.11,.09,.11),skin,piv); arms[s]=piv
    return dict(root=root,head=head,mouth=mouth,brows=brows,eyes=eyes,arms=arms,h=h)
STYLE={"Chaiwala":((.55,.2,.01),(.75,.35,.03),False),"Mummy":((.35,.01,.04),(.55,.04,.08),True),"Dadi":((.12,.03,.25),(.22,.08,.4),True),"Teacher":((.02,.08,.3),(.05,.16,.45),False)}
c1,c2,woman=STYLE[OTHER]
P=dict(O=person("O",-.75,2.0,mat("s1",(.75,.45,.33)),check("c1",c1,c2,9),woman),
       P=person("P",.75,1.95,mat("s2",(.55,.31,.19)),check("shirt",(.8,.55,.02),(.95,.8,.2),11),False))
def sign(t,loc,size,m):
    c=bpy.data.curves.new("t","FONT"); c.body=t; c.size=size; c.align_x="CENTER"; c.align_y="CENTER"; c.extrude=.01
    o=bpy.data.objects.new("t",c); sc.collection.objects.link(o); o.location=loc; o.rotation_euler=(math.pi/2,0,0); o.data.materials.append(m)
WHITE=mat("white",(.85,.85,.8))
def courtyard():
    box((0,0,-.1),(14,14,.2),check("tile",(.55,.52,.47),(.3,.3,.33),1.6))
    box((0,2.6,1.8),(14,.3,3.8),mat("wall",(.62,.45,.3)))
    wood=mat("wood",(.13,.05,.015),.4)
    box((0,2.42,1.3),(1.5,.08,2.6),wood,bev=.03); ball((.5,2.33,1.3),(.07,.07,.07),mat("g",(.8,.55,.1),.25))
    for x in (-2.4,2.4):
        box((x,2.4,2.1),(1.2,.08,1.1),mat("w",(.1,.3,.45),.15))
        for i in range(3): tube((x-.35+i*.35,2.3,1.55),(x-.35+i*.35,2.3,2.65),.025,BLACK)
    random.seed(2); leaf=mat("leaf",(.03,.2,.02))
    for x in (-2.6,-2.1,2.1,2.6):
        box((x,1.9,.2),(.45,.4,.4),mat("pot",(.35,.08,.03)),bev=.04)
        for i in range(14): ball((x+random.uniform(-.25,.25),1.9+random.uniform(-.2,.2),.55+random.uniform(-.1,.3)),(.16,.16,.14),leaf)
def classroom():
    box((0,0,-.1),(14,14,.2),check("floor",(.35,.2,.1),(.28,.15,.07),1.2))
    box((0,2.6,1.8),(14,.3,3.8),mat("cw",(.75,.68,.45)))
    box((0,2.4,2.75),(3.4,.08,1.7),mat("frame",(.18,.08,.02))); box((0,2.34,2.75),(3.15,.05,1.45),mat("board",(.02,.12,.07),.8))
    sign("CLASS 5",(0,2.3,3.1),.36,WHITE); sign("2 + 2 = ?",(0,2.3,2.7),.3,WHITE)
    desk=mat("desk",(.22,.1,.03))
    for x in (-2.4,2.4):
        for y in (.9,1.9):
            box((x,y,.75),(1,.5,.08),desk,bev=.02)
            for dx in (-.42,.42): box((x+dx,y,.36),(.08,.4,.72),desk)
def room():
    box((0,0,-.1),(14,14,.2),check("rfloor",(.5,.3,.2),(.42,.24,.15),2))
    box((0,2.6,1.8),(14,.3,3.8),mat("rw",(.2,.45,.48)))
    sofa=mat("sofa",(.3,.03,.05))
    box((0,2,.45),(3,.8,.5),sofa,bev=.12); box((0,2.3,1),(3,.3,.9),sofa,bev=.12)
    for x in (-1.65,1.65): box((x,2,.65),(.35,.8,.9),sofa,bev=.12)
    box((0,2.4,2.6),(1.5,.06,.9),mat("fr",(.6,.4,.05),.3)); box((0,2.35,2.6),(1.3,.04,.72),mat("pic",(.25,.55,.8)))
    ball((.3,2.32,2.75),(.13,.03,.13),mat("sunp",(.9,.6,.02)))
    box((-2.7,2.3,1.3),(.9,.4,2.6),mat("alm",(.15,.07,.02)),bev=.03)
    tube((2.6,1.9,0),(2.6,1.9,1.9),.05,BLACK); ball((2.6,1.9,2.05),(.35,.35,.28),mat("lamp",(.9,.75,.4)))
def shop():
    box((0,0,-.1),(14,14,.2),mat("road",(.18,.17,.16),.9))
    box((0,2.6,1.6),(6,.3,3.2),mat("sw",(.1,.3,.55)))
    red,cream=mat("red",(.55,.02,.02)),mat("cream",(.9,.85,.65))
    for i in range(12):
        x=-2.75+i*.5; box((x,2.0,3.0),(.5,1,.08),red if i%2 else cream,rz=(.3,0,0)); ball((x,1.5,2.82),(.25,.04,.16),red if i%2 else cream)
    box((0,1.45,3.4),(2.8,.06,.55),mat("board2",(.2,.07,.01))); sign("CHAI DUKAAN",(0,1.4,3.4),.3,WHITE)
    wd=mat("counter",(.25,.11,.03))
    box((0,1.6,.55),(3.6,.6,1.1),wd,bev=.04)
    steel=mat("steel",(.55,.55,.58),.2)
    ball((-1.2,1.6,1.35),(.3,.3,.25),steel); tube((-.95,1.6,1.35),(-.72,1.6,1.56),.05,steel)
    for i in range(4): tube((.5+i*.25,1.45,1.1),(.5+i*.25,1.45,1.3),.07,mat("glass%d"%i,(.6,.28,.08),.15))
    for x in (-2.9,2.9): tube((x,1.5,0),(x,1.5,3),.07,wd)
dict(courtyard=courtyard,classroom=classroom,room=room,shop=shop)[J.get("scene","courtyard")]()
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; bg=w.node_tree.nodes["Background"]; bg.inputs[0].default_value=(.45,.62,.9,1); bg.inputs[1].default_value=.55
sun=bpy.data.objects.new("s",bpy.data.lights.new("s","SUN")); sun.data.energy=3.2; sun.data.angle=.1; sun.rotation_euler=(math.radians(45),math.radians(25),0); sc.collection.objects.link(sun)
cam=bpy.data.objects.new("c",bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera=cam
sc.render.engine="CYCLES"; sc.cycles.samples=12; sc.cycles.use_denoising=False; sc.cycles.max_bounces=3
sc.render.resolution_x,sc.render.resolution_y=360,640; sc.render.use_persistent_data=True
def pose(i):
    who,sub,amp=meta[i]; turns=[k for k in range(len(meta)) if k==0 or meta[k][1]!=meta[k-1][1]]
    start=max(k for k in turns if k<=i); n=turns.index(start); j=i-start
    for k,c in P.items():
        t=k==who; m=amp if t and amp>.12 else 0
        c["mouth"].scale=(.24-.07*m,.05,.04+.14*m)
        angry=(k=="O")
        for s,b in zip((-1,1),c["brows"]): b.rotation_euler=(0,(-s*.35 if angry else s*.25),0)
        for e in c["eyes"]: e.scale.z=.01 if i%31<2 else .08
        c["head"].rotation_euler=(0,.07*math.sin(i*.9) if t else 0,(.28 if k=="O" else -.28))
        c["root"].location.z=.025*abs(math.sin(i*1.1)) if t else 0
        for s,a in c["arms"].items():
            front=(s==1 if k=="O" else s==-1)
            a.rotation_euler=(0,-s*(1.1+.25*math.sin(i*.8)),0) if t and front else (0,0,0)
    if n==0 and j<8: pos,aim=Vector((0,-7.2+j*.12,2.1)),Vector((0,0,1.45))
    else:
        c=P[who]; x=c["root"].location.x; side=1 if who=="O" else -1
        d=3.7-.02*j-(.6 if n==3 else 0)
        pos,aim=Vector((x+side*1.1,-d,c["h"]+(.25 if n%2 else -.15))),Vector((x*.85,0,c["h"]-.22))
    cam.data.lens=42; cam.location=pos; cam.rotation_euler=(aim-pos).to_track_quat("-Z","Y").to_euler()
import os
os.makedirs("fr",exist_ok=True)
for i in range(min(len(meta),int(os.environ.get("MAX_FRAMES") or 10**6))):
    pose(i); sc.render.filepath=os.path.abspath(f"fr/{i:04d}.png"); bpy.ops.render.render(write_still=True)
