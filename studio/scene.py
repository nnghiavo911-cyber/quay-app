import bpy,bmesh,math,sys,random,os
HERE=os.path.dirname(os.path.abspath(__file__));os.makedirs(HERE+'/out',exist_ok=True)
from mathutils import Vector
SC,PASS,PCT,SPP=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])   # tile|lacquer|paper  bg|nobg|arm
OUT=HERE+f'/out/{SC}_{PASS}.'+('jpg' if PASS=='bg' else 'png')
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene;col=S.collection
FW,DIST=18.6,34.0; DX,DY=-2.75,0.05            # bề ngang khung, khoảng cách camera, tâm máy
CX,CY,R=DX-1.68,DY,2.74; PX,PY=DX+2.62,DY+1.82; L=4.56; AZ=1.62
D=math.hypot(PX-CX,PY-CY);BASE=math.atan2(CY-PY,CX-PX)
REST=BASE+math.acos((D*D+L*L-3.28**2)/(2*D*L))
def mat(name):
    m=bpy.data.materials.new(name);m.use_nodes=True;n=m.node_tree;return m,n,n.nodes['Principled BSDF']
def simple(name,c,rough=.5,metal=0,coat=0,aniso=0,bump=0,bs=60,coatr=.05,tang=None):
    m,n,b=mat(name);b.inputs['Base Color'].default_value=(*c,1);b.inputs['Roughness'].default_value=rough;b.inputs['Metallic'].default_value=metal
    b.inputs['Coat Weight'].default_value=coat;b.inputs['Coat Roughness'].default_value=coatr
    if aniso:
        b.inputs['Anisotropic'].default_value=aniso;t=n.nodes.new('ShaderNodeTangent');t.direction_type='RADIAL';t.axis='Z';n.links.new(t.outputs[0],b.inputs['Tangent'])
    if bump:
        t=n.nodes.new('ShaderNodeTexNoise');t.inputs['Scale'].default_value=bs;t.inputs['Detail'].default_value=4;g=n.nodes.new('ShaderNodeTexCoord');n.links.new(g.outputs['Object'],t.inputs['Vector'])
        u=n.nodes.new('ShaderNodeBump');u.inputs['Strength'].default_value=bump;u.inputs['Distance'].default_value=.02;n.links.new(t.outputs[0],u.inputs['Height']);n.links.new(u.outputs[0],b.inputs['Normal'])
    return m
def N(n,t,**k):
    x=n.nodes.new('ShaderNode'+t)
    for a,v in k.items():
        if a in x.inputs: x.inputs[a].default_value=v
        else: setattr(x,a,v)
    return x
def ramp(n,src,stops,interp='LINEAR'):
    r=n.nodes.new('ShaderNodeValToRGB');r.color_ramp.interpolation=interp;e=r.color_ramp.elements
    while len(e)<len(stops): e.new(.5)
    for q,(p,c) in zip(e,stops): q.position=p;q.color=(*c,1) if len(c)==3 else c
    n.links.new(src,r.inputs[0]);return r.outputs[0]
def math_(n,op,a,b=None):
    x=n.nodes.new('ShaderNodeMath');x.operation=op
    for i,v in enumerate((a,b)):
        if v is None: continue
        if isinstance(v,(int,float)): x.inputs[i].default_value=v
        else: n.links.new(v,x.inputs[i])
    return x.outputs[0]
def mix(n,f,a,b):
    x=n.nodes.new('ShaderNodeMix');x.data_type='RGBA'
    for i,v in((0,f),(6,a),(7,b)):
        if isinstance(v,(int,float)): x.inputs[i].default_value=v
        elif isinstance(v,tuple): x.inputs[i].default_value=(*v,1)
        else: n.links.new(v,x.inputs[i])
    return x.outputs[2]
def add(name,me,m,loc=(0,0,0),rot=0,bev=0,seg=4,parent=None):
    o=bpy.data.objects.new(name,me);col.objects.link(o);o.location=loc;o.rotation_euler[2]=rot
    if m:me.materials.append(m)
    for p in me.polygons:p.use_smooth=True
    if bev:
        b=o.modifiers.new('b','BEVEL');b.width=bev;b.segments=seg;b.limit_method='ANGLE';b.angle_limit=.6;b.harden_normals=True
    else:
        me.set_sharp_from_angle(angle=.6)
    if parent:o.parent=parent
    return o
def prism(name,pts,z0,z1,m,**k):
    bm=bmesh.new();v=[bm.verts.new((x,y,z0)) for x,y in pts];f=bm.faces.new(v)
    r=bmesh.ops.extrude_face_region(bm,geom=[f]);bmesh.ops.translate(bm,vec=(0,0,z1-z0),verts=[q for q in r['geom'] if isinstance(q,bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);me=bpy.data.meshes.new(name);bm.to_mesh(me);return add(name,me,m,**k)
def circ(r,n=256,x=0,y=0):return [(x+r*math.cos(i*math.tau/n),y+r*math.sin(i*math.tau/n)) for i in range(n)]
def rrect(x0,y0,x1,y1,rl,rr,n=48):
    o=[]
    for cx,cy,r,a in((x1-rr,y1-rr,rr,0),(x0+rl,y1-rl,rl,90),(x0+rl,y0+rl,rl,180),(x1-rr,y0+rr,rr,270)):
        o+=[(cx+r*math.cos(math.radians(a+90*i/n)),cy+r*math.sin(math.radians(a+90*i/n))) for i in range(n+1)]
    return [p for i,p in enumerate(o) if math.dist(p,o[i-1])>1e-4]
def cyl(name,x,y,r,z0,z1,m,bev=.02,n=160,**k):return prism(name,circ(r,n),z0,z1,m,loc=(x,y,0),bev=bev,**k)
def lathe(name,prof,m,n=256,**k):   # prof: [(r,z)]
    bm=bmesh.new();rings=[[bm.verts.new((r*math.cos(i*math.tau/n),r*math.sin(i*math.tau/n),z)) for i in range(n)] for r,z in prof]
    for a,b in zip(rings,rings[1:]):
        for i in range(n):bm.faces.new((a[i],a[(i+1)%n],b[(i+1)%n],b[i]))
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);me=bpy.data.meshes.new(name);bm.to_mesh(me);return add(name,me,m,**k)
def tube(name,pts,r,m,parent=None):
    c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=10;c.use_fill_caps=True;s=c.splines.new('POLY');s.points.add(len(pts)-1)
    for p,q in zip(s.points,pts):p.co=(*q,1)
    for p in s.points:p.radius=1
    s.use_smooth=True;o=bpy.data.objects.new(name,c);c.materials.append(m);col.objects.link(o);o.parent=parent;return o
def xcyl(name,x0,x1,r,z,m,parent,bev=.015,n=96):  # trụ nằm dọc trục cần
    o=prism(name,circ(r,n),x0,x1,m,bev=bev,parent=parent);o.rotation_euler=(0,math.pi/2,0);o.location=(0,0,z);return o
def text(s,x,y,z,size,m,rot=0):
    c=bpy.data.curves.new('t','FONT');c.body=s;c.size=size;c.extrude=.002;c.space_character=1.25;c.align_x='CENTER';c.align_y='CENTER';o=bpy.data.objects.new('t',c);c.materials.append(m);o.location=(x,y,z);o.rotation_euler[2]=rot;col.objects.link(o);return o
def area(x,y,z,w,h,e,c=(1,1,1),aim=(0,0,0)):
    l=bpy.data.lights.new('a','AREA');l.shape='RECTANGLE';l.size=w;l.size_y=h;l.energy=e;l.color=c;o=bpy.data.objects.new('a',l);o.location=(x,y,z);o.rotation_euler=(Vector(aim)-o.location).to_track_quat('-Z','Y').to_euler();col.objects.link(o);o.visible_camera=False;return o
def world(c,s):
    w=bpy.data.worlds.new('w');S.world=w;w.use_nodes=True;b=w.node_tree.nodes['Background'];b.inputs[0].default_value=(*c,1);b.inputs[1].default_value=s
def hide(o):o.visible_camera=False

armE=bpy.data.objects.new('arm',None);col.objects.link(armE);armE.location=(PX,PY,0);armE.rotation_euler[2]=REST
armObjs=[];base=[];floor=None

if SC!='paper':
    T=SC=='tile';G=SC=='wood';C=SC=='clear'
    # ---- vật liệu
    steel=simple('steel',(.80,.79,.77),.13 if G else .22,1) if T or G or C else simple('brass',(.83,.56,.22),.2,1)
    brushed=simple('brushed',(.74,.73,.70),.3,1,aniso=.8) if T or G or C else simple('brushedb',(.78,.52,.2),.3,1,aniso=.8)
    dark=simple('dark',(.018,.018,.02),.45,bump=.15,bs=200)
    felt=simple('felt',(.02,.02,.021),.95,bump=.5,bs=90)
    accent=simple('acc',(.42,.09,.035),.35,coat=.6) if T else simple('bone',(.78,.70,.56),.4,coat=.5)
    if G:accent=simple('red',(.48,.012,.016),.28,coat=.8)
    if C:accent=simple('cor',(.75,.13,.03),.3,coat=.7)
    def acrylic(name,c,rough=0,ior=1.42,sh=.86):   # mica: tia bóng đổ đi xuyên qua, nhuốm nhẹ màu
        m,n,b=mat(name);b.inputs['Base Color'].default_value=(*c,1);b.inputs['Transmission Weight'].default_value=1;b.inputs['Roughness'].default_value=rough;b.inputs['IOR'].default_value=ior
        lp=N(n,'LightPath');tr=N(n,'BsdfTransparent');tr.inputs[0].default_value=(*[x*sh for x in c],1);ms=N(n,'MixShader');n.links.new(lp.outputs['Is Shadow Ray'],ms.inputs[0]);n.links.new(b.outputs[0],ms.inputs[1]);n.links.new(tr.outputs[0],ms.inputs[2]);n.links.new(ms.outputs[0],n.nodes['Material Output'].inputs[0]);return m
    # gỗ óc chó / sơn mài son
    wood,n,b=mat('wood');tc=N(n,'TexCoord');mp=N(n,'Mapping');mp.inputs['Scale'].default_value=(.16,1.5,1.5);n.links.new(tc.outputs['Object'],mp.inputs[0])
    n1=N(n,'TexNoise',Scale=2.2,Detail=8,Distortion=.9);n.links.new(mp.outputs[0],n1.inputs['Vector'])
    mp2=N(n,'Mapping');mp2.inputs['Scale'].default_value=(.5,26,26);n.links.new(tc.outputs['Object'],mp2.inputs[0]);n2=N(n,'TexNoise',Scale=3,Detail=5);n.links.new(mp2.outputs[0],n2.inputs['Vector'])
    c1=ramp(n,n1.outputs[0],[(.3,(.055,.022,.009)),(.47,(.17,.075,.03)),(.56,(.10,.042,.017)),(.72,(.24,.115,.05))]);c2=ramp(n,n2.outputs[0],[(.3,(.55,.55,.55)),(.6,(1,1,1))])
    mx=n.nodes.new('ShaderNodeMix');mx.data_type='RGBA';mx.blend_type='MULTIPLY';mx.inputs[0].default_value=.8;n.links.new(c1,mx.inputs[6]);n.links.new(c2,mx.inputs[7]);n.links.new(mx.outputs[2],b.inputs['Base Color'])
    b.inputs['Roughness'].default_value=.42;b.inputs['Coat Weight'].default_value=.25;b.inputs['Coat Roughness'].default_value=.25;bu=N(n,'Bump',Strength=.12,Distance=.01);n.links.new(n2.outputs[0],bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
    if T: plate=simple('enamel',(.30,.43,.36),.34,coat=.5,coatr=.12,bump=.035,bs=14)
    else:
        plate,n,b=mat('son');tc=N(n,'TexCoord');q=N(n,'TexNoise',Scale=.9,Detail=7,Distortion=1.6);n.links.new(tc.outputs['Object'],q.inputs['Vector'])
        n.links.new(ramp(n,q.outputs[0],[(.32,(.045,.004,.003)),(.5,(.16,.011,.006)),(.68,(.27,.026,.010))]),b.inputs['Base Color']);b.inputs['Roughness'].default_value=.3;b.inputs['Coat Weight'].default_value=1;b.inputs['Coat Roughness'].default_value=.04
    if G:plate=simple('powder',(.017,.017,.018),.40,bump=.10,bs=75)
    body=wood if T else plate if G else simple('ebony',(.012,.008,.007),.25,coat=1)
    # ---- thân
    if not C:
        for z,i in((.0,.14),):base.append(prism('foot',rrect(-5+i,-3.2+i,5-i,3.2-i,3.0,1.25),0,.12,dark,loc=(DX,DY,0)))
        base.append(prism('body',rrect(-5,-3.2,5,3.2,3.12,1.35),.12,.92,body,loc=(DX,DY,0),bev=.09,seg=6))
        base.append(prism('plate',rrect(-4.8,-3.0,4.8,3.0,2.93,1.16),.90,1.0,plate,loc=(DX,DY,0),bev=.035,seg=5))
    else:
        ac=acrylic('ac',(.955,.975,.985));cop=simple('cop',(.90,.42,.22),.25,1);pcb=simple('pcb',(.012,.030,.060),.38,coat=.6,coatr=.15);blk_=simple('chip',(.02,.02,.022),.4);wht=simple('wh',(.8,.8,.78),.4)
        out=rrect(-5,-3.2,5,3.2,3.12,1.35)
        base.append(prism('bot',out,.14,.34,ac,loc=(DX,DY,0),bev=.075,seg=6));base.append(prism('top',out,.78,1.0,ac,loc=(DX,DY,0),bev=.075,seg=6))
        for x,y in((4.35,2.55),(4.35,-2.55),(1.75,2.82),(1.75,-2.82),(-3.55,2.5),(-3.55,-2.5)):   # trụ thép nối hai tấm
            base.append(cyl('st',DX+x,DY+y,.15,0,1.03,steel));base.append(cyl('st2',DX+x,DY+y,.075,1.03,1.05,dark,n=6,bev=0))
        # bo mạch
        bx,by=DX+1.95,DY-1.72
        base.append(prism('pcb',rrect(0,0,2.6,2.35,.1,.1,8),.42,.47,pcb,loc=(bx,by,0),bev=.008))
        random.seed(11)
        for i in range(17):   # đường mạch gấp khúc 45 độ
            y=.16+i*.125;x0=.12+random.random()*.5;k=random.uniform(.5,1.2);d_=random.choice((-1,1))*random.uniform(.05,.28);e_=random.uniform(1.6,2.45)
            p_=[(bx+x0,by+y,.473),(bx+x0+k,by+y,.473),(bx+x0+k+abs(d_),by+max(.1,min(2.25,y+d_)),.473),(bx+e_,by+max(.1,min(2.25,y+d_)),.473)]
            c=bpy.data.curves.new('tr','CURVE');c.dimensions='3D';c.bevel_depth=.009;q=c.splines.new('POLY');q.points.add(3)
            for u_,v_ in zip(q.points,p_):u_.co=(*v_,1)
            o=bpy.data.objects.new('tr',c);c.materials.append(cop);col.objects.link(o);base.append(o)
            for v_ in(p_[0],p_[-1]):base.append(cyl('pad',v_[0],v_[1],.03,.47,.478,cop,bev=0,n=20))
        for x,y,w,h_ in((.95,1.35,.62,.62),(1.85,.62,.42,.28),(.45,.55,.3,.42)):
            base.append(prism('ic',[(0,0),(w,0),(w,h_),(0,h_)],.48,.56,blk_,loc=(bx+x,by+y,0),bev=.012))
            for i in range(int(w/.075)):
                for yy in(-.05,h_):base.append(prism('pin',[(0,0),(.03,0),(.03,.05),(0,.05)],.475,.5,steel,loc=(bx+x+.02+i*.075,by+y+yy,0)))
        for x,y,q in((2.1,1.95,.15),(2.1,1.52,.15),(1.72,1.9,.1)):
            base.append(cyl('cap',bx+x,by+y,q,.47,.74,simple('capb',(.03,.05,.16),.35),bev=.02));base.append(cyl('capt',bx+x,by+y,q*.8,.74,.745,steel,bev=0))
        led,n,b=mat('led');b.inputs['Base Color'].default_value=(1,.3,.06,1);b.inputs['Emission Color'].default_value=(1,.25,.04,1);b.inputs['Emission Strength'].default_value=9
        base.append(cyl('led',bx+.25,by+2.1,.045,.47,.53,led,n=32))
        # động cơ, puly, dây đai, ổ trục
        mx,my=DX+1.62,DY+2.05
        base+=[cyl('mot',mx,my,.46,.36,.70,brushed,bev=.03),cyl('mc',mx,my,.3,.70,.72,cop),cyl('mp',mx,my,.12,.70,.78,steel)]
        base+=[lathe('hub',[(1.9,.5),(1.9,.64),(1.78,.66),(1.74,.60),(.62,.60),(.58,.70),(.2,.72),(.001,.72)],brushed,loc=(CX,CY,0))]
        for i in range(6):
            a_=i*math.tau/6+.3;0 and base.append(cyl('hh',CX+1.2*math.cos(a_),CY+1.2*math.sin(a_),.27,.601,.604,dark,bev=0))
        vx,vy=mx-CX,my-CY;dd_=math.hypot(vx,vy);an=math.atan2(vy,vx);f_=math.acos((1.91-.13)/dd_)
        pts=[(CX+1.915*math.cos(an+f_+i*(math.tau-2*f_)/80),CY+1.915*math.sin(an+f_+i*(math.tau-2*f_)/80),.57) for i in range(81)]+[(mx+.13*math.cos(an-f_+i*2*f_/20),my+.13*math.sin(an-f_+i*2*f_/20),.57 if 0 else .74) for i in range(21)];pts.append(pts[0])
        base.append(tube('belt',pts,.022,accent))
        # dây điện từ trụ cần về bo mạch
        for i,cc in enumerate(((.75,.06,.04),(.9,.9,.88),(.03,.30,.55),(.95,.55,.05))):
            x0,y0=PX-.12+i*.08,PY-.2;x1,y1=bx+1.0+i*.12,by+2.28
            base.append(tube('w',[(x0+(x1-x0)*t+.28*math.sin(t*math.pi)*(1+.18*i),y0+(y1-y0)*t,.60+.05*math.sin(t*9+i)) for t in [j/40 for j in range(41)]],.024,simple('wr%d'%i,cc,.45)))
    if not T and not G and not C:  # chỉ đồng chạy viền
        a=rrect(-4.83,-3.03,4.83,3.03,2.96,1.19);base.append(tube('inlay',[(x+DX,y+DY,.925) for x,y in a]+[(a[0][0]+DX,a[0][1]+DY,.925)],.022,steel))
    # mâm: vành phay, mép bo
    if C:
        base.append(lathe('platter',[(2.97,1.02),(2.98,1.10),(2.94,1.15),(.05,1.15),(.05,1.02),(2.97,1.02)],acrylic('pl',(.93,.95,.97),.10,1.2),loc=(CX,CY,0)))
    elif not G:
        base.append(lathe('gap',[(3.0,1.001),(2.93,.999),(2.9,.97)],dark,loc=(CX,CY,0)))
        base.append(lathe('platter',[(2.90,.96),(2.92,1.12),(2.905,1.155),(2.87,1.17),(2.81,1.17),(2.79,1.15),(.05,1.15)],brushed,loc=(CX,CY,0)))
    else:   # vành mâm vát, bốn hàng chấm
        base.append(lathe('gap',[(3.10,1.002),(3.05,1.002)],dark,loc=(CX,CY,0)))
        base.append(lathe('platter',[(3.06,1.0),(3.06,1.03),(3.045,1.045),(3.02,1.045)],steel,loc=(CX,CY,0)))
        base.append(lathe('band',[(3.022,1.043),(2.805,1.165)],dark,loc=(CX,CY,0)))
        base.append(lathe('lip',[(2.81,1.16),(2.80,1.18),(2.775,1.18),(2.765,1.15),(.05,1.15)],steel,loc=(CX,CY,0)))
        bm=bmesh.new()
        for k_,q in enumerate((.14,.38,.62,.86)):
            rr_=3.022-.217*q;zz=1.043+.122*q+.006
            for i in range(168):
                a=(i+.5*(k_%2))*math.tau/168;bm.faces.new([bm.verts.new((rr_*math.cos(a)+.019*math.cos(t*math.tau/12),rr_*math.sin(a)+.019*math.sin(t*math.tau/12),zz)) for t in range(12)])
        me=bpy.data.meshes.new('dots');bm.to_mesh(me);base.append(add('dots',me,simple('dot',(.85,.84,.82),.3,1),loc=(CX,CY,0)))
    if not C:base.append(lathe('mat',[(2.79,1.15),(2.785,1.165),(.05,1.165)],felt,loc=(CX,CY,0)))
    # đĩa than: rãnh dị hướng, dải bài nhạc có độ nhám khác nhau
    vin,n,b=mat('vinyl');b.inputs['Base Color'].default_value=(.008,.008,.009,1);b.inputs['Anisotropic'].default_value=.93;b.inputs['Specular IOR Level'].default_value=.62
    t=N(n,'Tangent');t.direction_type='RADIAL';t.axis='Z';n.links.new(t.outputs[0],b.inputs['Tangent'])
    tc=N(n,'TexCoord');sp=N(n,'SeparateXYZ');n.links.new(tc.outputs['Object'],sp.inputs[0]);rr=math_(n,'SQRT',math_(n,'ADD',math_(n,'MULTIPLY',sp.outputs[0],sp.outputs[0]),math_(n,'MULTIPLY',sp.outputs[1],sp.outputs[1])))
    n1=N(n,'TexNoise',Scale=17,Detail=9,Roughness=.72);n1.noise_dimensions='1D';n.links.new(rr,n1.inputs['W'])
    rg=ramp(n,n1.outputs[0],[(.32,(.17,)*3),(.68,(.36,)*3)])
    gaps=0
    for g in(1.42,1.77,2.03,2.36):
        gaps=math_(n,'MAXIMUM',gaps,math_(n,'LESS_THAN',math_(n,'ABSOLUTE',math_(n,'SUBTRACT',rr,g)),.011))
    smooth=math_(n,'MAXIMUM',gaps,math_(n,'MAXIMUM',math_(n,'LESS_THAN',rr,1.17),math_(n,'GREATER_THAN',rr,2.655)))
    n.links.new(mix(n,smooth,rg,(.13,.13,.13)),b.inputs['Roughness']);n.links.new(mix(n,smooth,(.93,)*3,(.2,)*3),b.inputs['Anisotropic'])
    w=N(n,'TexWave',Scale=1);h=math_(n,'SINE',math_(n,'MULTIPLY',rr,230));bu=N(n,'Bump',Strength=.05,Distance=.004);n.links.new(h,bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
    if C:   # nhựa màu tím khói
        b.inputs['Base Color'].default_value=(.42,.30,.74,1);b.inputs['Transmission Weight'].default_value=.93;b.inputs['IOR'].default_value=1.3
        for l in list(b.inputs['Roughness'].links):n.links.remove(l)
        n.links.new(mix(n,smooth,ramp(n,n1.outputs[0],[(.32,(.10,)*3),(.68,(.24,)*3)]),(.03,)*3),b.inputs['Roughness'])
        lp=N(n,'LightPath');tr=N(n,'BsdfTransparent');tr.inputs[0].default_value=(.50,.42,.86,1);ms=N(n,'MixShader');n.links.new(lp.outputs['Is Shadow Ray'],ms.inputs[0]);n.links.new(b.outputs[0],ms.inputs[1]);n.links.new(tr.outputs[0],ms.inputs[2]);n.links.new(ms.outputs[0],n.nodes['Material Output'].inputs[0])
    base.append(lathe('record',([(.03,1.168),(R-.02,1.168)] if C else [])+[(R-.02,1.165),(R,1.185),(R-.012,1.205),(R-.05,1.213),(R-.09,1.205),(1.1,1.205),(1.05,1.2),(1.0,1.2),(.03,1.2)],vin,n=512,loc=(CX,CY,0)))
    lab=simple('label',(.8,.8,.8),.55,bump=.06,bs=70);base.append(cyl('label',CX,CY,.99,1.2,1.212,lab,bev=.004,n=256))
    base.append(lathe('spindle',[(.085,1.212),(.085,1.222),(.045,1.226),(.045,1.36),(.03,1.395),(.001,1.4)],steel,n=64,loc=(CX,CY,0)))
    # núm vặn phay khía, gờ chia vạch, cần gạt
    def knob(x,y,r,a):
        base.append(lathe('kb',[(r*1.28,1.0),(r*1.28,1.012),(r*1.2,1.02),(r,1.02)],steel,loc=(x,y,0)))
        pts=[((r-(.014 if i%2 else 0))*math.cos(i*math.tau/240),(r-(.014 if i%2 else 0))*math.sin(i*math.tau/240)) for i in range(240)]
        base.append(prism('k',pts,1.02,1.34,brushed,loc=(x,y,0)));base.append(lathe('kt',[(r-.015,1.34),(r-.05,1.37),(r*.72,1.37),(r*.68,1.355),(.001,1.35)],brushed,loc=(x,y,0)))
        base.append(prism('kl',[(-.014,r*.42),(.014,r*.42),(.014,r*.92),(-.014,r*.92)],1.36,1.376,accent,loc=(x,y,0),rot=a))
    KX=-.5 if C else 0;knob(DX+3.02+KX,DY-2.2-(.12 if C else 0),.30,.7);knob(DX+3.98+KX,DY-2.2-(.12 if C else 0),.30,-.5)
    ink=simple('inkw',(.72,.72,.70),.5) if G or C else simple('ink',(.03,.05,.04),.5) if T else steel
    text('QUAY',DX+(4.0 if C else 3.5),DY+(1.1 if C else -1.42),1.0,.2,ink);text('33      45',DX+3.02+KX,DY-2.68-(.12 if C else 0),1.0,.1,ink);text('VOLUME',DX+3.98+KX,DY-2.68-(.12 if C else 0),1.0,.1,ink)
    for x,y in(() if C else ((4.35,2.5),)):
        base.append(lathe('scr',[(.07,1.0),(.065,1.012),(.001,1.014)],steel,n=48,loc=(DX+x,DY+y,0)))
    # trụ cần + gác cần
    base.append(lathe('tb',[(.62,1.0),(.62,1.05),(.58,1.08),(.47,1.08),(.45,1.06),(.36,1.06),(.36,1.3),(.33,1.33),(.001,1.33)],dark if G else brushed,loc=(PX,PY,0)))
    if G:base.append(lathe('tbr',[(.5,1.085),(.49,1.095),(.475,1.095),(.465,1.085)],steel,loc=(PX,PY,0)))
    rx,ry=PX+math.cos(REST)*3.05,PY+math.sin(REST)*3.05
    base.append(lathe('rest',[(.15,1.0),(.15,1.02),(.06,1.04),(.05,1.44),(.001,1.45)],steel,n=64,loc=(rx,ry,0)))
    o=prism('fork',[(-.05,-.11),(.05,-.11),(.05,.11),(-.05,.11)],1.42,1.53,dark,loc=(rx,ry,0),rot=REST,bev=.02);base.append(o)
    # ---- cần đĩa (trục x, kim ở L)
    A=armE;z=AZ
    bend=(lambda t:.20*math.sin(math.tau*max(0,min(1,(t-.12)/.88)))*(1-.25*t)) if G else (lambda t:0)
    armObjs+=[tube('tube',[(-.95,0,z)]+[(x_,bend(x_/(L-.42)),z) for x_ in [(L-.42)*i/90 for i in range(91)]],.062 if G else .052,steel,A),
      lathe('gim',[(.27,1.34),(.27,1.72),(.24,1.75),(.15,1.75),(.13,1.735),(.001,1.735)],brushed,n=128,parent=A),
      xcyl('cw',-1.12,-.66,.235,z,dark if G else brushed if not T else steel,A,bev=.03),xcyl('cw2',-.64,-.55,.2,z,dark,A),xcyl('col',L-.56,L-.40,.085,z,dark,A)]
    for s in(-1,1):armObjs.append(prism('yoke',[(-.2,s*.3-.035),(.2,s*.3-.035),(.2,s*.3+.035),(-.2,s*.3+.035)],1.34,1.74,steel,bev=.02,parent=A))
    hs=[(L-.42,-.075),(L-.3,-.13),(L+.12,-.13),(L+.16,-.09),(L+.16,.09),(L+.12,.13),(L-.3,.13),(L-.42,.075)]
    armObjs+=[prism('head',hs,z-.05,z+.03,dark if G else accent,bev=.02,parent=A),prism('cart',[(L-.24,-.1),(L+(.34 if G else .1),-.1),(L+(.34 if G else .1),.1),(L-.24,.1)],z-.28,z-.05,accent if G else dark,bev=.02,parent=A),
      tube('lift',[(L-.02,.12,z),(L-.02,.3,z+.01),(L+.0,.38,z+.05)],.016,steel,A)]
    for yy in(-.06,.06):armObjs.append(lathe('hs',[(.028,z+.03),(.024,z+.045),(.001,z+.046)],steel,n=32,loc=(L-.1,yy,0),parent=A))

    # ---- mặt nền
    fl=prism('floor',[(-20,-20),(20,-20),(20,20),(-20,20)],-.3,0,None);floor=fl
    if T:
        m,n,b=mat('tile');fl.data.materials.append(m);TS=2.35
        g=N(n,'TexCoord');mp=N(n,'Mapping');mp.inputs['Scale'].default_value=(1/TS,)*3;mp.inputs['Location'].default_value=(.33,.42,0);n.links.new(g.outputs['Object'],mp.inputs[0])
        im=N(n,'TexImage');im.image=bpy.data.images.load(HERE+'/tile.png');n.links.new(mp.outputs[0],im.inputs[0])
        fr=N(n,'VectorMath');fr.operation='FRACTION';n.links.new(mp.outputs[0],fr.inputs[0]);sp=N(n,'SeparateXYZ');n.links.new(fr.outputs[0],sp.inputs[0])
        e=lambda s:math_(n,'MINIMUM',s,math_(n,'SUBTRACT',1,s));ed=math_(n,'MINIMUM',e(sp.outputs[0]),e(sp.outputs[1]))
        fo=N(n,'VectorMath');fo.operation='FLOOR';n.links.new(mp.outputs[0],fo.inputs[0]);wn=N(n,'TexWhiteNoise');wn.noise_dimensions='3D';n.links.new(fo.outputs[0],wn.inputs['Vector'])
        big=N(n,'TexNoise',Scale=.7,Detail=9,Roughness=.65);n.links.new(g.outputs['Object'],big.inputs['Vector']);fine=N(n,'TexNoise',Scale=38,Detail=6,Roughness=.7);n.links.new(g.outputs['Object'],fine.inputs['Vector'])
        tone=ramp(n,wn.outputs[0],[(0,(.80,.78,.75)),(1,(1,1,1))])
        def mul(a,b_,f):
            x=n.nodes.new('ShaderNodeMix');x.data_type='RGBA';x.blend_type='MULTIPLY';x.inputs[0].default_value=f;n.links.new(a,x.inputs[6]);n.links.new(b_,x.inputs[7]);return x.outputs[2]
        c=mul(im.outputs[0],tone,1);c=mul(c,ramp(n,big.outputs[0],[(.3,(.72,.67,.6)),(.62,(1,1,1))]),.75);c=mul(c,ramp(n,fine.outputs[0],[(.3,(.72,)*3),(.6,(1,1,1))]),.6)
        gm=math_(n,'LESS_THAN',ed,.0075);c=mix(n,gm,c,(.16,.125,.09));n.links.new(c,b.inputs['Base Color'])
        n.links.new(ramp(n,big.outputs[0],[(.3,(.62,)*3),(.7,(.33,)*3)]),b.inputs['Roughness'])
        hh=math_(n,'ADD',ramp(n,ed,[(.004,(0,0,0)),(.016,(1,1,1))]),math_(n,'MULTIPLY',fine.outputs[0],.12));bu=N(n,'Bump',Strength=.6,Distance=.03);n.links.new(hh,bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
    elif C:   # mặt giấy xám sáng
        m,n,b=mat('sweep');fl.data.materials.append(m);b.inputs['Base Color'].default_value=(.085,.088,.098,1);b.inputs['Roughness'].default_value=.6
        q=N(n,'TexNoise',Scale=60,Detail=6);g=N(n,'TexCoord');n.links.new(g.outputs['Object'],q.inputs['Vector']);bu=N(n,'Bump',Strength=.10,Distance=.01);n.links.new(q.outputs[0],bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
        h_=2.2;base.append(prism('sleeve',rrect(-h_,-h_,h_,h_,.035,.035,6),.045,.09,simple('sleeve',(.8,.8,.8),.5),loc=(6.0,.95,0),rot=-.05,bev=.012))
        base.append(prism('pvc',rrect(-h_-.09,-h_-.09,h_+.16,h_+.09,.05,.05,6),.02,.04,ac,loc=(6.0,.95,0),rot=-.05,bev=.008))
    elif G:   # mặt bàn óc chó: vân vòm là đường đồng mức của nhiễu kéo dài theo thớ
        m,n,b=mat('table');fl.data.materials.append(m);g=N(n,'TexCoord');sp=N(n,'SeparateXYZ');n.links.new(g.outputs['Object'],sp.inputs[0])
        BW=4.7;yy=math_(n,'DIVIDE',math_(n,'ADD',sp.outputs[1],21.1),BW);bid=math_(n,'FLOOR',yy);fy=math_(n,'FRACT',yy)
        cb=N(n,'CombineXYZ');n.links.new(math_(n,'ADD',sp.outputs[0],math_(n,'MULTIPLY',bid,13.7)),cb.inputs[0]);n.links.new(sp.outputs[1],cb.inputs[1]);n.links.new(math_(n,'MULTIPLY',bid,5.3),cb.inputs[2])
        def st(sx,sy,**k):
            mp=N(n,'Mapping');mp.inputs['Scale'].default_value=(sx,sy,1);n.links.new(cb.outputs[0],mp.inputs[0]);q=N(n,'TexNoise',**k);n.links.new(mp.outputs[0],q.inputs['Vector']);return q.outputs[0]
        field=math_(n,'ADD',st(.085,.42,Scale=1,Detail=2.5,Roughness=.42),math_(n,'MULTIPLY',st(.5,5,Scale=1,Detail=5),.035))
        ring=math_(n,'FRACT',math_(n,'MULTIPLY',field,31));fib=st(.55,46,Scale=1,Detail=6,Roughness=.7);pore=st(1.6,75,Scale=1,Detail=3);hue=st(.12,.55,Scale=1.3,Detail=4)
        c=ramp(n,hue,[(.3,(.115,.040,.015)),(.5,(.20,.076,.028)),(.7,(.30,.125,.047))])
        def mul(a,b_,f):
            x=n.nodes.new('ShaderNodeMix');x.data_type='RGBA';x.blend_type='MULTIPLY';x.inputs[0].default_value=f;n.links.new(a,x.inputs[6]);n.links.new(b_,x.inputs[7]);return x.outputs[2]
        c=mul(c,ramp(n,ring,[(0,(.62,.52,.45)),(.12,(1,1,1)),(.55,(.88,.84,.80)),(.93,(.36,.26,.20)),(1,(.62,.52,.45))]),.85)
        c=mul(c,ramp(n,fib,[(.32,(.50,.43,.38)),(.62,(1,1,1))]),.7);c=mul(c,ramp(n,pore,[(.30,(.22,.16,.13)),(.40,(1,1,1))]),.7)
        wn=N(n,'TexWhiteNoise');wn.noise_dimensions='1D';n.links.new(bid,wn.inputs['W']);c=mul(c,ramp(n,wn.outputs[0],[(0,(.72,.68,.64)),(1,(1,1,1))]),.9)
        seam=math_(n,'LESS_THAN',math_(n,'MINIMUM',fy,math_(n,'SUBTRACT',1,fy)),.0028);c=mix(n,seam,c,(.018,.007,.003));n.links.new(c,b.inputs['Base Color'])
        n.links.new(ramp(n,fib,[(.3,(.46,)*3),(.7,(.30,)*3)]),b.inputs['Roughness']);b.inputs['Coat Weight'].default_value=.35;b.inputs['Coat Roughness'].default_value=.22
        bu=N(n,'Bump',Strength=.16,Distance=.008);n.links.new(math_(n,'ADD',pore,math_(n,'MULTIPLY',fib,.6)),bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
        # vỏ đĩa: mặt trắng, ảnh bìa được nhuộm lên trong app
        cv=simple('sleeve',(.8,.8,.8),.5,coat=.15,coatr=.3,bump=.05,bs=40);h_=2.2
        base.append(prism('inner',rrect(-h_+.05,-h_+.05,h_+.07,h_-.05,.02,.02,4),.03,.06,dark,loc=(6.0,.95,0),rot=-.05))
        base.append(prism('sleeve',rrect(-h_,-h_,h_,h_,.035,.035,6),.065,.11,cv,loc=(6.0,.95,0),rot=-.05,bev=.012))
    else:
        # vóc đen, vỏ trứng khảm và vàng lá, phủ bóng
        m,n,b=mat('voc');fl.data.materials.append(m);g=N(n,'TexCoord');sp=N(n,'SeparateXYZ')
        wob=N(n,'TexNoise',Scale=.33,Detail=5,Roughness=.55);n.links.new(g.outputs['Object'],wob.inputs['Vector']);n.links.new(g.outputs['Object'],sp.inputs[0])
        # dải uốn: khoảng cách tới đường cong y=f(x)
        cur=math_(n,'ADD',math_(n,'MULTIPLY',math_(n,'SINE',math_(n,'ADD',math_(n,'MULTIPLY',sp.outputs[0],.30),.35)),1.55),-3.35)
        dd=math_(n,'ADD',math_(n,'SUBTRACT',sp.outputs[1],cur),math_(n,'MULTIPLY',math_(n,'SUBTRACT',wob.outputs[0],.5),4.2));ad=math_(n,'ABSOLUTE',dd)
        v=N(n,'TexVoronoi',Scale=7.5,Randomness=1);n.links.new(g.outputs['Object'],v.inputs['Vector']);ve=N(n,'TexVoronoi',Scale=7.5,Randomness=1);ve.feature='DISTANCE_TO_EDGE';n.links.new(g.outputs['Object'],ve.inputs['Vector'])
        sc=N(n,'SeparateColor');n.links.new(v.outputs['Color'],sc.inputs[0])
        keep=math_(n,'GREATER_THAN',math_(n,'SUBTRACT',math_(n,'SUBTRACT',1.12,math_(n,'MULTIPLY',ad,1.5)),sc.outputs[0]),0)
        egg=math_(n,'MULTIPLY',keep,math_(n,'GREATER_THAN',ve.outputs[0],.035))
        gn=N(n,'TexNoise',Scale=5.5,Detail=12,Roughness=.72);n.links.new(g.outputs['Object'],gn.inputs['Vector'])
        gold=math_(n,'GREATER_THAN',math_(n,'SUBTRACT',gn.outputs[0],math_(n,'MULTIPLY',ad,.075)),.535);gold=math_(n,'MULTIPLY',gold,math_(n,'SUBTRACT',1,egg))
        sv=N(n,'TexVoronoi',Scale=16);n.links.new(g.outputs['Object'],sv.inputs['Vector']);ss=N(n,'SeparateColor');n.links.new(sv.outputs['Color'],ss.inputs[0])
        dust=math_(n,'MULTIPLY',math_(n,'GREATER_THAN',ss.outputs[1],.955),math_(n,'LESS_THAN',sv.outputs['Distance'],.22));gold=math_(n,'MAXIMUM',gold,math_(n,'MULTIPLY',dust,math_(n,'SUBTRACT',1,egg)))
        dep=N(n,'TexNoise',Scale=.5,Detail=6,Distortion=1.2);n.links.new(g.outputs['Object'],dep.inputs['Vector'])
        c=ramp(n,dep.outputs[0],[(.35,(.006,.004,.004)),(.55,(.02,.006,.004)),(.72,(.075,.012,.005))])
        c=mix(n,egg,c,ramp(n,sc.outputs[1],[(0,(.50,.41,.29)),(1,(.80,.73,.60))]));c=mix(n,gold,c,ramp(n,gn.outputs[0],[(.5,(.55,.27,.06)),(.66,(.95,.62,.22))]));n.links.new(c,b.inputs['Base Color'])
        n.links.new(math_(n,'MULTIPLY',gold,.95),b.inputs['Metallic']);b.inputs['Roughness'].default_value=.38;b.inputs['Coat Weight'].default_value=1;b.inputs['Coat Roughness'].default_value=.06
        bu=N(n,'Bump',Strength=.25,Distance=.01);n.links.new(math_(n,'ADD',egg,math_(n,'MULTIPLY',gold,.5)),bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
    if T:  # thẻ giấy để in tên bài
        cm,n,b=mat('card');fb=N(n,'TexNoise',Scale=30,Detail=8,Roughness=.7);g=N(n,'TexCoord');n.links.new(g.outputs['Object'],fb.inputs['Vector'])
        n.links.new(ramp(n,fb.outputs[0],[(.3,(.70,.62,.48)),(.7,(.80,.73,.60))]),b.inputs['Base Color']);b.inputs['Roughness'].default_value=.85;bu=N(n,'Bump',Strength=.3,Distance=.01);n.links.new(fb.outputs[0],bu.inputs['Height']);n.links.new(bu.outputs[0],b.inputs['Normal'])
        card=prism('card',rrect(-2.15,-1.5,2.15,1.5,.05,.05,4),.03,.055,cm,loc=(5.75,.15,0),rot=-.045);base.append(card)
    # ---- ánh sáng
    if G:
        world((.75,.82,1),.16)
        area(-10,9,13,7,9,1250,(1,.82,.62),(0,0,0));k_=area(-5,15,20,3.2,7,2100,(1,.93,.84),(CX,CY,0));f_=area(2,-15,20,2.6,6,1000,(1,.88,.74),(CX,CY,0));area(9,11,14,4,8,650,(.80,.88,1),(2,0,0));area(-13,-5,6,3,3,420,(1,.58,.28),(-3,0,0))
        s=bpy.data.lights.new('sun','SUN');s.energy=1.5;s.angle=.10;s.color=(1,.80,.58);so=bpy.data.objects.new('sun',s);so.rotation_euler=Vector((.62,-.55,-1)).to_track_quat('-Z','Y').to_euler();col.objects.link(so)
    elif C:
        world((.80,.88,1),.13);S.cycles.max_bounces=16;S.cycles.transmission_bounces=14
        area(-11,10,12,8,8,1050,(1,.96,.92),(0,0,0));area(11,8,9,2,12,520,(.78,.86,1),(1,0,0));area(0,-13,7,12,2,380,(1,.86,.78),(0,0,0));area(-12,0,2.5,1.2,12,420,(.85,.9,1),(0,0,.8))
        s=bpy.data.lights.new('sun','SUN');s.energy=4.6;s.angle=.05;s.color=(1,.95,.88);so=bpy.data.objects.new('sun',s);so.rotation_euler=Vector((.55,-.60,-1)).to_track_quat('-Z','Y').to_euler();col.objects.link(so)
    elif T:
        world((.62,.74,.9),.42)
        s=bpy.data.lights.new('sun','SUN');s.energy=5.2;s.angle=.028;s.color=(1,.83,.62);so=bpy.data.objects.new('sun',s);dv=Vector((.62,-.50,-.95));so.rotation_euler=dv.to_track_quat('-Z','Y').to_euler();col.objects.link(so)
        area(-7,8,13,9,7,420,(1,.95,.88),(CX,0,1))
        if PASS!='nobg':
            # khung cửa và tàu lá chắn nắng ở độ cao h, dời ngược hướng nắng
            gm=simple('gobo',(.1,.1,.1),1);h=9.0;off=Vector((-dv.x/-dv.z*h,-dv.y/-dv.z*h));random.seed(4);gob=[]
            def bar(cx,cy,w,hh,a):
                o=prism('g',[(-w/2,-hh/2),(w/2,-hh/2),(w/2,hh/2),(-w/2,hh/2)],h,h+.02,gm,loc=(cx+off.x,cy+off.y,0),rot=a);gob.append(o)
            ang=.5
            for i,(t,w) in enumerate(((-10.2,7),(-2.3,.42),(3.9,.42),(11.6,5.5))):   # song cửa
                bar(-math.sin(ang)*t,math.cos(ang)*t,40,w,ang)
            bar(3.1,-.6,.34,40,ang)
            for k,(bx,by,a0,ln) in enumerate(((11.5,6.2,3.45,8),(11,2.5,3.0,6.5),(10.5,-7.5,2.3,7))):
                for i in range(26):
                    t=i/26;x=bx+math.cos(a0+t*.35)*ln*t;y=by+math.sin(a0+t*.35)*ln*t
                    for sd in(-1,1):
                        a=a0+t*.35+sd*(.8-.35*t);l=1.9*math.sin(math.pi*(.12+.85*t))+.2;wd=.17
                        o=prism('lf',[(0,0),(l*.35,wd),(l,0),(l*.35,-wd)],h-1,h-.99,gm,loc=(x+off.x,y+off.y,0),rot=a+random.uniform(-.08,.08));gob.append(o)
            for o in gob:hide(o);o.visible_glossy=False
            if PASS=='arm':
                for o in gob:o.hide_render=True
    else:
        world((.5,.3,.2),.05)
        area(-8,8,10,5,4,1500,(1,.66,.38),(-3,0,0));area(8,9,12,9,1.2,420,(1,.8,.6),(3,0,0));area(2,-11,8,8,2,130,(.55,.7,1),(0,0,0))
else:
    # giấy cắt lớp: render trắng, màu được nhuộm trong app theo ảnh bìa
    pw=simple('paper',(.82,.82,.82),.95,bump=.35,bs=26);CX,CY=3.9,-.25;PX,PY=CX+4.3,CY+1.82;k=1.62
    floor=prism('floor',[(-20,-20),(20,-20),(20,20),(-20,20)],-.3,0,pw)
    def sh(nm,r,z,h=.07):base.append(cyl(nm,CX,CY,r,z,z+h,pw,bev=.012,n=512))
    base.append(prism('side',[(CX+.6,-20),(20,-20),(20,20),(CX+.6,20)],0,.07,pw))
    for i,r in enumerate((4.9,4.35,3.75,3.1,2.45)):sh('r%d'%i,r,.07+i*.14,.09)
    L2=6.1;AZ=1.15;D=math.hypot(PX-CX,PY-CY)
    PX,PY=8.35,4.3;armE.location=(PX,PY,0);D=math.hypot(PX-CX,PY-CY);BASE=math.atan2(CY-PY,CX-PX);armE.rotation_euler[2]=BASE+math.acos((D*D+L2*L2-5.35**2)/(2*D*L2))
    armObjs+=[prism('a',[(-.2,-.11),(L2-.5,-.11),(L2-.5,.11),(-.2,.11)],AZ,AZ+.07,pw,bev=.01,parent=armE),prism('h',rrect(L2-.75,-.24,L2+.2,.24,.06,.06,6),AZ+.07,AZ+.15,pw,bev=.01,parent=armE),
      prism('p',circ(.62),AZ+.07,AZ+.15,pw,bev=.012,parent=armE),prism('p2',circ(.3),AZ+.17,AZ+.25,pw,bev=.012,parent=armE)]
    world((1,1,1),.55)
    s=bpy.data.lights.new('sun','SUN');s.energy=1.9;s.angle=.12;so=bpy.data.objects.new('sun',s);so.rotation_euler=Vector((.6,-.7,-1)).to_track_quat('-Z','Y').to_euler();col.objects.link(so)

# ---- camera
c=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',c);co.location=(0,0,DIST);col.objects.link(co);S.camera=co
if SC=='paper':c.type='ORTHO';c.ortho_scale=FW
else:c.sensor_width=36;c.lens=36*DIST/FW
S.render.resolution_x,S.render.resolution_y=3200,2080;S.render.resolution_percentage=PCT
S.render.engine='CYCLES';S.cycles.samples=SPP;S.cycles.use_denoising=True;S.cycles.max_bounces=max(6,16 if SC=='clear' else 6);S.cycles.use_adaptive_sampling=True;S.cycles.adaptive_threshold=.02;S.cycles.sample_clamp_indirect=4
S.view_settings.view_transform='Standard' if SC=='paper' else 'AgX'
if SC!='paper':S.view_settings.look='AgX - Medium High Contrast'
f=S.render.image_settings
if PASS=='bg':f.file_format='JPEG';f.quality=93
else:f.file_format='PNG';f.color_mode='RGBA';S.render.film_transparent=True
if PASS=='arm':
    for o in base+[floor]:hide(o)
    for o in col.objects:
        if o.type=='FONT':hide(o)
elif PASS in('bg','nobg'):
    for o in armObjs:o.hide_render=True
    if PASS=='nobg':floor.is_shadow_catcher=True;S.cycles.film_transparent_glass=True;S.cycles.film_transparent_roughness=.3
if PASS=='test':
    f.color_mode='RGB';S.render.film_transparent=False
p=lambda x,y,z:((x*(1 if SC=='paper' else DIST/(DIST-z))/FW+.5),(.5-y*(1 if SC=='paper' else DIST/(DIST-z))/FW*3200/2080))
print('GEO',SC,dict(disc=p(CX,CY,1.21),label=.99*DIST/(DIST-1.21)/FW,R=R*DIST/(DIST-1.21)/FW,pivot=p(PX,PY,AZ),rest=math.degrees(armE.rotation_euler[2])))
if len(sys.argv)>5:   # CROP: render lại một vùng nhỏ
    S.render.use_border=S.render.use_crop_to_border=True
    S.render.border_min_x,S.render.border_max_x,S.render.border_min_y,S.render.border_max_y=map(float,sys.argv[5].split(','))
    OUT=OUT.replace('.','_patch.')
S.render.filepath=OUT;bpy.ops.render.render(write_still=True)
