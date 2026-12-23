bl_info = {
    "name": "Figure Poser",
    "author": "neiltheblue",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar (N) > Figure Poser",
    "description": "Re-pose 3D STL figures using quick rig limbs, pose brush tools, and STL export",
    "category": "Rigging",
}

if "bpy" in locals():
    import importlib

    importlib.reload(utils)
    importlib.reload(properties)
    importlib.reload(operators)
    importlib.reload(ui)
else:
    import bpy
    from . import operators, properties, ui, utils

def register():
    properties.register()
    operators.register()
    ui.register()

def unregister():
    ui.unregister()
    operators.unregister()
    properties.unregister()

if __name__ == "__main__":
    register()
