import sys

# Only numeric seed input is needed. Detach the Windows IME before creating
# the game window, including any GUI threads started by the renderer.
if sys.platform == "win32":
    import ctypes
    ctypes.windll.imm32.ImmDisableIME(0xFFFFFFFF)

from world import N, STEP, World
import math
import random
from time import monotonic
from panda3d.core import Point3
from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, PNMImage, Texture, WindowProperties, loadPrcFileData)
from direct.showbase.ShowBase import ShowBase
from direct.gui.DirectGui import DirectFrame, DirectLabel, DirectButton, DirectSlider, DirectEntry
from direct.gui import DirectGuiGlobals as DGG

loadPrcFileData("", "window-title OpenSimplex Island Studio\nwin-size 1280 760\nsync-video true\naudio-library-name null")
DARK = (.06,.14,.16,1)
INK = (.88,.95,.89,1)
MINT = (.52,.88,.73,1)
SPAN = N*STEP


def land_color(h, biome):
    if biome == "sand": return (.88,.69,.43)
    if biome == "snow": return (.87,.94,.98)
    if h < 7: return (.45,.68,.43)
    if h < 17: return (.32,.54,.38)
    return (.30,.48,.34)


class Mesh:
    def __init__(self):
        self.data = GeomVertexData("land", GeomVertexFormat.getV3c4(), Geom.UHStatic)
        self.pos = GeomVertexWriter(self.data,"vertex")
        self.col = GeomVertexWriter(self.data,"color")
        self.tris = GeomTriangles(Geom.UHStatic)

    def triangle(self,a,b,c,color):
        start = self.pos.getWriteRow()
        for p in (a,b,c):
            self.pos.addData3(*p)
            self.col.addData4(*color,1)
        self.tris.addVertices(start,start+1,start+2)

    def quad(self,a,b,c,d,color):
        self.triangle(a,b,c,color)
        self.triangle(a,c,d,color)

    def attach(self,parent):
        geom = Geom(self.data)
        geom.addPrimitive(self.tris)
        node = GeomNode("islands")
        node.addGeom(geom)
        result = parent.attachNewNode(node)
        result.setTwoSided(True)
        return result


class Studio(ShowBase):
    def __init__(self):
        super().__init__()
        if sys.platform == "win32" and hasattr(self.win, "getWindowHandle"):
            hwnd = self.win.getWindowHandle().getIntHandle()
            ctypes.windll.imm32.ImmAssociateContextEx(ctypes.c_void_p(hwnd),None,0)
        self.disableMouse()
        self.setBackgroundColor(.63,.81,.86)
        self.camLens.setNearFar(.08,1800)
        self.seed = 42
        self.params = None
        self.model = self.spawn = None
        self.walking = False
        self.angle = 35
        self.drag = None
        self.keys = set()
        self.panel = DirectFrame(parent=self.a2dTopLeft,pos=(.04,0,-.04), frameSize=(0,.59,-1.89,0),frameColor=DARK)
        def label(s,z,scale=.038):
            return DirectLabel(parent=self.panel,text=s,pos=(.295,0,z),scale=scale,text_fg=INK,frameColor=DARK)
        label("ISLAND STUDIO",-.09,.061)
        label("OpenSimplex terrain",-.155)
        self.entry = DirectEntry(parent=self.panel,initialText="42",width=7,scale=.045,pos=(.055,0,-.26),focus=0,command=self.change_seed)
        DirectButton(parent=self.panel,text="Seed",scale=.046,pos=(.44,0,-.26),command=lambda:self.change_seed(self.entry.get()))
        self.sliders = []
        self.labels = []
        for i,(name,limits,value) in enumerate([("Ocean %",(10,85),42),("Relief",(1,100),45)]):
            z = -.40-i*.16
            self.labels.append((name,label(name,z)))
            self.sliders.append(DirectSlider(parent=self.panel,range=limits,value=value,pageSize=1,scale=.235,pos=(.295,0,z-.065)))
        label("Choose a landing point",-.91)
        self.map = DirectFrame(parent=self.panel,pos=(.295,0,-1.22),frameSize=(-.26,.26,-.26,.26),state=DGG.NORMAL)
        self.map.bind(DGG.B1PRESS,self.select)
        self.note = label("Click land on the map", -1.56,.032)
        DirectButton(parent=self.panel,text="Explore",scale=.058,pos=(.295,0,-1.69),frameColor=MINT,command=self.enter)
        label("Drag scene to orbit", -1.83,.031)
        self.hud = DirectLabel(text="WASD  Move     Mouse  Look     Space x2  Fly     Space/Shift  Up/Down     Click  Fire     Esc  Menu",parent=self.a2dBottomCenter,pos=(0,0,.07),scale=.044,text_fg=INK,frameColor=DARK)
        self.walk_hint = self.hud["text"]
        self.hud.hide()
        self.paused = False
        self.shots = []
        self.flashes = []
        self.particles = []
        self.sphere = self.loader.loadModel("models/misc/sphere")
        tube = Mesh()
        for i in range(10):
            angles = [math.tau*j/10 for j in (i,i+1)]
            rim = [(.11*math.cos(t),.11*math.sin(t)) for t in angles]
            (x,z),(u,v) = rim
            tint = .26+.08*math.cos(angles[0])
            tube.quad((x,0,z),(u,0,v),(u,.68,v),(x,.68,z),(tint,.38,.30))
            tube.quad((x,.68,z),(u,.68,v),(.78*u,.68,.78*v),(.78*x,.68,.78*z),(.65,.66,.55))
            tube.triangle((.78*x,.68,.78*z),(.78*u,.68,.78*v),(0,.65,0),(.08,.10,.09))
        self.launcher = tube.attach(self.camera)
        self.launcher.setPos(.24,.46,-.18)
        self.launcher.setH(8)
        self.launcher.hide()
        self.reticle = DirectLabel(text="+",scale=.04,frameColor=(0,0,0,0),text_fg=INK)
        self.reticle.hide()
        self.dialog = DirectFrame(frameSize=(-.48,.48,-.23,.23),frameColor=DARK,sortOrder=20)
        DirectLabel(parent=self.dialog,text="Return to the map?",scale=.06,pos=(0,0,.08),frameColor=DARK,text_fg=INK)
        for x,title,action in [(-.21,"Resume",self.resume),(.21,"Return",self.overview)]:
            DirectButton(parent=self.dialog,text=title,pos=(x,0,-.09),scale=.055,command=action)
        self.dialog.hide()
        self.last_build = 0
        for k in (*"wasd","shift"):
            self.accept(k,self.keys.add,[k])
            self.accept(k+"-up",self.keys.discard,[k])
        self.accept("escape",self.escape)
        self.accept("space-up",self.keys.discard,["space"])
        self.accept("space",self.jump)
        self.accept("mouse1-up",self.end_drag)
        self.accept("mouse1",self.start_drag)
        self.taskMgr.add(self.update,"studio")

    def change_seed(self,value):
        try:
            self.seed = int(value)
            self.entry["focus"] = 0
        except ValueError:
            self.note["text"] = "Enter an integer seed"

    def start_drag(self):
        if self.walking:
            if not self.paused and len(self.shots)<12 and monotonic()-self.last_fire>.22:
                self.last_fire = monotonic()
                orb = self.sphere.copyTo(self.render)
                orb.setScale(.22)
                orb.setColor(1,.55,.08,1)
                direction = self.camera.getQuat(self.render).getForward()
                orb.setPos(self.camera.getPos()+direction*.8)
                self.shots.append((orb,direction))
            return
        if self.mouseWatcherNode.hasMouse() and self.mouseWatcherNode.getMouseX() > -1+.65/self.getAspectRatio():
            self.drag = self.mouseWatcherNode.getMouseX()

    def end_drag(self):
        self.drag = None

    def orbit(self):
        a = math.radians(self.angle)
        self.camera.setPos(SPAN/2+30+280*math.sin(a),SPAN/2-280*math.cos(a),225)
        self.camera.lookAt(SPAN/2-26*math.cos(a),SPAN/2-26*math.sin(a),0)
        self.camLens.setFov(65)

    def rebuild(self,values):
        self.world = w = World(self.seed,*values,size=48)
        mesh = Mesh()
        self.atlas = PNMImage(N,N,3)
        houses = set(w.houses)
        for y in range(N):
            for x in range(N):
                points = [((x+i)*STEP,(y+j)*STEP,w.z[y+j,x+i]) for i,j in ((0,0),(1,0),(1,1),(0,1))]
                for a,b,c in ((points[0],points[1],points[2]),(points[0],points[2],points[3])):
                    h = (a[2]+b[2]+c[2])/3
                    color = (.70,.57,.40) if (x,y) in w.roads else land_color(h,w.biomes[y,x])
                    shade = max(.68,min(1.17,1+(a[2]-c[2])*.045))
                    mesh.triangle(a,b,c,tuple(min(1,v*shade) for v in color))
                h = w.height((x+.5)*STEP,(y+.5)*STEP)
                color = (.12,.48,.61) if h <= .08 else land_color(h,w.biomes[y,x])
                if (x,y) in w.roads: color = (.88,.73,.50)
                if (x,y) in houses: color = (.70,.28,.17)
                self.atlas.setXel(x,N-1-y,*color)
        mesh.quad((0,0,0),(SPAN,0,0),(SPAN,SPAN,0),(0,SPAN,0),(.16,.55,.66))
        rng = random.Random(self.seed)
        for _ in range(260):
            x,y = rng.randrange(N),rng.randrange(N)
            if w.biomes[y,x] == "sand" or not w.dry(x,y) or (x,y) in houses or (x,y) in w.roads: continue
            cx,cy = (x+.5)*STEP,(y+.5)*STEP
            z = w.height(cx,cy)
            for radius,base,peak,color in [(.36,z-.3,z+2.8,(.38,.25,.14)),(1.45,z+1,z+4.8,(.15,.40,.27))]:
                ring = [(cx+radius*math.cos(i*math.pi/3),cy+radius*math.sin(i*math.pi/3),base) for i in range(6)]
                for i in range(6):
                    mesh.triangle(ring[i-1],ring[i],(cx,cy,peak),color)
        new = mesh.attach(self.render)
        self.buildings = {}
        for x,y in w.houses:
            mesh = Mesh()
            cx,cy = (x+.5)*STEP,(y+.5)*STEP
            corners = [(cx+i,cy+j) for i,j in ((-1.45,-1.3),(1.45,-1.3),(1.45,1.3),(-1.45,1.3))]
            top = max(w.height(*p) for p in corners)+rng.uniform(2.5,4)
            for i,p in enumerate(corners):
                q = corners[(i+1)%4]
                mesh.quad((*p,w.height(*p)-1),(*q,w.height(*q)-1),(*q,top),(*p,top),(.82-i*.055,.75-i*.055,.61-i*.055))
                mesh.triangle((*p,top),(*q,top),(cx,cy,top+1.3),(.62-i*.055,.31,.20))
            front = cy-1.31
            for offset,bottom,width,height,color in [(0,w.height(cx,front)-.2,.72,2.1,(.31,.20,.13)),(-.94,top-1.35,.56,.75,(.34,.63,.76)),(.94,top-1.35,.56,.75,(.34,.63,.76))]:
                left = cx+offset-width/2
                mesh.quad((left,front,bottom),(left+width,front,bottom),(left+width,front,bottom+height),(left,front,bottom+height),color)
            self.buildings[x,y] = mesh.attach(new),top+1.3
        if self.model: self.model.removeNode()
        self.model = new
        self.animals = []
        self.particles.clear()
        sites = sorted(w.roads)
        rng.shuffle(sites)
        for x,y in sites[:9]:
            cx,cy = (x+.5)*STEP,(y+.5)*STEP
            bird = new.attachNewNode("chicken")
            for position,scale,color in [
                ((0,0,.60),(.38,.53,.35),(1,.94,.77)),
                ((0,.36,.96),(.24,.24,.26),(1,.97,.82)),
                ((0,.39,1.20),(.08,.14,.12),(.84,.13,.09)),
                ((0,.58,.94),(.11,.15,.07),(1,.61,.12)),
                ((-.21,-.42,.74),(.15,.28,.24),(.78,.65,.48)),
                ((-.16,0,.22),(.046,.048,.21),(.95,.60,.13)),
                ((.16,0,.22),(.046,.048,.21),(.95,.60,.13)),
                ((-.20,.46,1.01),(.038,.04,.04),(.12,.10,.08)),
                ((.20,.46,1.01),(.038,.04,.04),(.12,.10,.08))]:
                part = self.sphere.copyTo(bird)
                part.setPos(*position)
                part.setScale(*scale)
                part.setColor(*color,1)
            bird.flattenStrong()
            bird.setPos(cx,cy,w.height(cx,cy))
            bird.setH(rng.randrange(360))
            self.animals.append(bird)
        pasture = [(x,y) for y in range(N) for x in range(N)
                   if w.dry(x,y) and (x,y) not in houses and (x,y) not in sites[:9]]
        rng.shuffle(pasture)
        for i,(x,y) in enumerate(pasture[:12]):
            kind = "cow" if i%2==0 else "pig"
            animal = self.make_livestock(kind)
            cx,cy = (x+.5)*STEP,(y+.5)*STEP
            animal.setPos(cx,cy,w.height(cx,cy))
            animal.setH(rng.randrange(360))
            self.animals.append(animal)
        self.spawn = None
        self.note["text"] = "Click land on the map"
        self.paint_map()
        self.orbit()

    def make_livestock(self,kind):
        animal = self.model.attachNewNode(kind)
        cow = kind == "cow"
        coat = (.94,.91,.81) if cow else (.96,.61,.62)
        dark = (.21,.19,.16)
        def part(pos,scale,color):
            piece = self.sphere.copyTo(animal)
            piece.setPos(*pos)
            piece.setScale(*scale)
            piece.setColor(*color,1)
        part((0,0,1),(.57,.94,.52),coat)
        part((0,.84,1.28),(.39,.42,.39),coat)
        part((0,1.18,1.17),(.31,.16,.18),(.80,.47,.43))
        for side in (-1,1):
            part((side*.36,.79,1.52),(.17,.13,.16),coat)
            part((side*.27,1.09,1.40),(.05,.05,.05),dark)
            part((side*.12,1.32,1.18),(.034,.03,.045),dark)
            for end in (-1,1):
                part((side*.33,end*.53,.47),(.12,.13,.45),coat)
            if cow:
                part((side*.49,.1,1.12),(.12,.37,.30),dark)
                part((side*.25,.81,1.64),(.08,.09,.17),(.81,.73,.53))
        animal.flattenStrong()
        animal.setScale(1.22 if cow else .83)
        return animal

    def paint_map(self):
        pic = PNMImage(self.atlas)
        if self.spawn:
            x,y = (int(t/STEP) for t in self.spawn)
            for dx,dy in ((0,0),(0,1),(0,-1),(1,0),(-1,0)):
                if 0<=x+dx<N and 0<=y+dy<N:
                    pic.setXel(x+dx,N-1-y-dy,1,.12,.24)
        tex = Texture()
        tex.load(pic)
        tex.setMagfilter(Texture.FTNearest)
        self.map["frameTexture"] = tex

    def allowed(self,x,y):
        if not (0<=x<SPAN and 0<=y<SPAN and self.world.height(x,y)>.08): return False
        i,j = int(x/STEP),int(y/STEP)
        return (i,j) not in self.world.houses or abs(x-(i+.5)*STEP)>1.5 or abs(y-(j+.5)*STEP)>1.35

    def select(self,event):
        if not self.mouseWatcherNode.hasMouse(): return
        mouse = self.mouseWatcherNode.getMouse()
        p = self.map.getRelativePoint(self.render2d,Point3(mouse.x,0,mouse.y))
        x,y = (p.x/.52+.5)*SPAN,(p.z/.52+.5)*SPAN
        self.spawn = (x,y) if self.allowed(x,y) else None
        self.note["text"] = "Landing point ready" if self.spawn else "Choose open land"
        self.paint_map()

    def cursor(self,hidden):
        props = WindowProperties()
        props.setCursorHidden(hidden)
        self.win.requestProperties(props)

    def center(self):
        return self.win.getXSize()//2,self.win.getYSize()//2

    def enter(self):
        if not self.spawn: return
        self.x,self.y = self.spawn
        self.yaw = self.pitch = self.lift = self.speed_z = 0
        self.walking = True
        self.flying = False
        self.last_jump = self.last_fire = -100
        self.entry["focus"] = 0
        self.drag = None
        self.launcher.show()
        self.reticle.show()
        self.panel.hide()
        self.hud["text"] = self.walk_hint
        self.hud.show()
        self.keys.clear()
        self.camLens.setFov(82)
        self.win.movePointer(0,*self.center())
        self.cursor(True)

    def escape(self):
        if not self.walking: return
        if self.paused:
            self.resume()
            return
        self.paused = True
        self.keys.clear()
        self.cursor(False)
        self.dialog.show()

    def resume(self):
        self.paused = False
        self.dialog.hide()
        self.keys.clear()
        self.win.movePointer(0,*self.center())
        self.cursor(True)

    def overview(self):
        if not self.walking: return
        self.walking = False
        self.cursor(False)
        self.paused = False
        self.dialog.hide()
        self.launcher.hide()
        self.reticle.hide()
        self.drag = None
        self.keys.clear()
        for node,_ in self.shots+self.flashes: node.removeNode()
        self.shots.clear()
        self.flashes.clear()
        self.hud.hide()
        self.panel.show()
        self.orbit()

    def jump(self):
        if not self.walking or self.paused or "space" in self.keys: return
        self.keys.add("space")
        now = monotonic()
        if now-self.last_jump < .36:
            if self.flying and not self.allowed(self.x,self.y): return
            self.flying = not self.flying
            self.lift = max(2,self.lift) if self.flying else self.lift
            if self.flying:
                self.flight_z = max(0,self.world.height(self.x,self.y))+1.75+self.lift
            self.hud["text"] = ("FLYING   WASD  Move    Space / Shift  Altitude    Double-space  Land"
                                if self.flying else self.walk_hint)
            self.speed_z = 0
            self.last_jump = -100
        else:
            self.last_jump = now
            if not self.flying and self.lift == 0: self.speed_z = 7

    def scatter(self,x,y,z,kind):
        feathers = kind == 'feathers'
        for _ in range(18 if feathers else 12):
            particle = self.sphere.copyTo(self.model)
            particle.setPos(x,y,z)
            if feathers:
                particle.setScale(.055,.19,.035)
                particle.setColor(1,.96,.83,1)
            elif kind == "blood":
                particle.setScale(.08,.08,.13)
                particle.setColor(.69,.025,.035,1)
            else:
                particle.setScale(random.uniform(.15,.45),.27,.22)
                particle.setColor(*random.choice([(.66,.34,.21),(.83,.73,.56)]),1)
            speed = 3 if feathers else 6
            velocity = [random.uniform(-speed,speed),random.uniform(-speed,speed),random.uniform(3,8)]
            self.particles.append((particle,velocity,0,feathers))

    def stain(self,x,y):
        mesh = Mesh()
        z = self.world.height
        ring = []
        for i in range(12):
            r = random.uniform(.38,.85)
            px = min(SPAN-.01,max(0,x+r*math.cos(i*math.pi/6)))
            py = min(SPAN-.01,max(0,y+r*math.sin(i*math.pi/6)))
            ring.append((px,py,z(px,py)+.04))
        for i in range(12):
            mesh.triangle((x,y,z(x,y)+.04),ring[i-1],ring[i],(.44,.055,.04))
        mesh.attach(self.model).setDepthOffset(1)

    def animate_particles(self,dt):
        active = []
        for part,v,age,feather in self.particles:
            age += dt
            x,y,z = part.getPos()
            nx,ny = x+v[0]*dt,y+v[1]*dt
            if age>3 or not (0<=nx<SPAN and 0<=ny<SPAN):
                part.removeNode()
                continue
            floor = max(0,self.world.height(nx,ny))+.05
            if z>floor:
                v[2] -= (6 if feather else 16)*dt
                part.setPos(nx,ny,max(floor,z+v[2]*dt))
                part.setR(part.getR()+dt*(260 if feather else 160))
            active.append((part,v,age,feather))
        self.particles = active

    @staticmethod
    def animal_distance(pos, animal):
        height = .62 if animal.getName()=="chicken" else animal.getSz()
        return math.dist(pos,(animal.getX(),animal.getY(),animal.getZ()+height))

    def effects(self,dt):
        self.animate_particles(dt)
        for animal in self.animals:
            x,y,_ = animal.getPos()
            angle = math.radians(animal.getH())
            speed = {"chicken":.90,"cow":1.05,"pig":1.20}[animal.getName()]
            nx,ny = x-dt*speed*math.sin(angle),y+dt*speed*math.cos(angle)
            if self.allowed(nx,ny):
                animal.setPos(nx,ny,self.world.height(nx,ny))
            else:
                animal.setH(animal.getH()+100)

        for orb,direction in self.shots[:]:
            pos = orb.getPos()
            for _ in range(4):
                pos += direction*(22*dt)
                if not (0<=pos.x<SPAN and 0<=pos.y<SPAN and -5<pos.z<160): break
                floor = max(0,self.world.height(pos.x,pos.y))
                cell = int(pos.x/STEP),int(pos.y/STEP)
                hit = cell in self.buildings and pos.z<=self.buildings[cell][1]
                animal_hit = any(self.animal_distance(pos,a)<(.72 if a.getName()=="chicken" else a.getSz()) for a in self.animals)
                if pos.z<=floor or hit or animal_hit:
                    for animal in self.animals[:]:
                        if self.animal_distance(pos,animal)>=5: continue
                        x,y,z = animal.getPos()
                        chicken = animal.getName()=="chicken"
                        self.scatter(x,y,z+(.6 if chicken else animal.getSz()),"feathers" if chicken else "blood")
                        self.stain(x,y)
                        self.animals.remove(animal)
                        animal.removeNode()
                    for (x,y),(node,roof) in list(self.buildings.items()):
                        cx,cy = (x+.5)*STEP,(y+.5)*STEP
                        if math.dist(pos,(cx,cy,min(roof,max(self.world.height(cx,cy),pos.z))))<6:
                            self.scatter(cx,cy,roof-1,"debris")
                            node.removeNode()
                            del self.buildings[x,y]
                            self.world.houses.remove((x,y))
                            self.atlas.setXel(x,N-1-y,*land_color(self.world.height(cx,cy),self.world.biomes[y,x]))
                    self.paint_map()
                    flash = self.sphere.copyTo(self.render)
                    flash.setPos(pos)
                    flash.setColor(1,.45,.08,1)
                    self.flashes.append((flash,0))
                    break
            else:
                orb.setPos(pos)
                continue
            orb.removeNode()
            self.shots.remove((orb,direction))
        active = []
        for flash,age in self.flashes:
            age += dt
            if age>.32: flash.removeNode()
            else:
                flash.setScale(.5+age*13)
                active.append((flash,age))
        self.flashes = active

    def update(self,task):
        if not self.walking:
            values = tuple(round(s["value"]) for s in self.sliders)
            if self.params != (self.seed,*values) and monotonic()-self.last_build>.10:
                self.rebuild(values)
                self.last_build = monotonic()
                self.params = (self.seed,*values)
                for (name,label),v in zip(self.labels,values): label["text"] = f"{name}   {v}"
            if self.drag is not None and self.mouseWatcherNode.hasMouse():
                curr = self.mouseWatcherNode.getMouseX()
                self.angle -= (curr-self.drag)*120
                self.drag = curr
                self.orbit()
        elif not self.paused and self.win.getProperties().getForeground():
            dt = min(.05,self.clock.getDt())
            cx,cy = self.center()
            p = self.win.getPointer(0)
            self.yaw -= (p.getX()-cx)*.15
            self.pitch = max(-85,min(85,self.pitch-(p.getY()-cy)*.15))
            self.win.movePointer(0,cx,cy)
            f = int("w" in self.keys)-int("s" in self.keys)
            r = int("d" in self.keys)-int("a" in self.keys)
            a = math.radians(self.yaw)
            step = dt*(18 if self.flying else 12)/max(1,math.hypot(f,r))
            x = self.x + (r*math.cos(a)-f*math.sin(a))*step
            y = self.y + (r*math.sin(a)+f*math.cos(a))*step
            if self.flying:
                self.x = min(SPAN-.01,max(0,x))
                self.y = min(SPAN-.01,max(0,y))
                ground = max(0,self.world.height(self.x,self.y))+1.75
                climb = int("space" in self.keys)-int("shift" in self.keys)
                self.flight_z = max(ground+1,min(140,self.flight_z+dt*21*climb))
                self.lift = self.flight_z-ground
                eye_z = self.flight_z
            else:
                if self.allowed(x,self.y): self.x = x
                if self.allowed(self.x,y): self.y = y
                self.lift = max(0,self.lift+self.speed_z*dt)
                self.speed_z = self.speed_z-19*dt if self.lift else 0
                eye_z = self.world.height(self.x,self.y)+1.75+self.lift
            self.camera.setPos(self.x,self.y,eye_z)
            self.effects(dt)
            self.camera.setHpr(self.yaw,self.pitch,0)
        return task.cont


if __name__ == "__main__":
    Studio().run()

