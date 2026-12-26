import math
import random
import sys
from collections import deque
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / ".deps"))
import numpy as np
from opensimplex import OpenSimplex

N = 64
STEP = 4
SNOWLINE = 12.0


@lru_cache(maxsize=8)
def noise_field(seed, size):
    noise = OpenSimplex(seed)
    scale = 5 + size * .23
    def sample(x, y):
        a, b = x / scale, y / scale
        return noise.noise2(a, b) + .32 * noise.noise2(a*2+17, b*2) + .1 * noise.noise2(a*4, b*4-9)
    return np.array([[sample(x, y) for x in range(N+1)] for y in range(N+1)])


class World:
    def __init__(self, seed, water, relief, size):
        raw = noise_field(seed, size)
        self.z = (raw - np.percentile(raw, water)) * (5 + relief * .36)
        corners = (self.z[:-1,:-1], self.z[1:,:-1], self.z[:-1,1:], self.z[1:,1:])
        lowest = np.minimum.reduce(corners)
        highest = np.maximum.reduce(corners)
        self.land = lowest > .05

        # Include the shore cell itself and its eight immediate neighbours.
        wet = np.pad(lowest <= 0, 1, constant_values=False)
        near_water = np.logical_or.reduce([wet[y:y+N,x:x+N] for y in range(3) for x in range(3)])
        shore = near_water & (highest > 0) & (highest <= 3)
        self.biomes = np.where(lowest >= SNOWLINE, "snow", np.where(shore, "sand", "grass"))
        self.houses = []
        self.roads = set()
        rng = random.Random(seed)
        cells = [(x,y) for y in range(1,N-1) for x in range(1,N-1) if self.dry(x,y)]
        rng.shuffle(cells)
        hubs = []
        for x,y in cells:
            if any(math.dist((x,y), h) < 9 for h in hubs):
                continue
            plots = [(x+dx,y+dy) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)) if self.dry(x+dx,y+dy)]
            if len(plots) < 2:
                continue
            self.houses.extend(plots[:3])
            hubs.append((x,y))
            if len(hubs) == 7:
                break
        blocked = set(self.houses)
        # Breadth-first search only crosses adjoining dry cells.
        for i, hub in enumerate(hubs):
            queue = deque([hub])
            parent = {hub: None}
            targets = set(hubs[:i])
            while targets and queue:
                p = queue.popleft()
                if p in targets:
                    while p is not None:
                        self.roads.add(p)
                        p = parent[p]
                    break
                for dx,dy in ((0,1),(1,0),(0,-1),(-1,0)):
                    q = (p[0]+dx,p[1]+dy)
                    if q not in parent and q not in blocked and self.dry(*q):
                        parent[q] = p
                        queue.append(q)
            self.roads.add(hub)

    def dry(self,x,y):
        return 0 <= x < N and 0 <= y < N and self.land[y,x]

    def height(self,x,y):
        u,v = x/STEP,y/STEP
        i,j = int(u),int(v)
        a,b = u-i,v-j
        z = self.z
        if a >= b:
            return (1-a)*z[j,i]+(a-b)*z[j,i+1]+b*z[j+1,i+1]
        return (1-b)*z[j,i]+(b-a)*z[j+1,i]+a*z[j+1,i+1]

