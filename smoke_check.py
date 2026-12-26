from studio import Studio, loadPrcFileData
from types import SimpleNamespace
loadPrcFileData("", "window-type offscreen\nload-display p3tinydisplay")
app = Studio()
app.update(SimpleNamespace(cont=1))
print(len(app.world.houses), len(app.world.roads), hasattr(app,"clock"))
app.graphicsEngine.renderFrame()
app.sliders[0]["value"] = 65
app.update(SimpleNamespace(cont=1))
print(app.params)
app.destroy()
