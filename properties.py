import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty

def _filter_mesh(self, obj):
    return obj.type == 'MESH'

def _filter_armature(self, obj):
    return obj.type == 'ARMATURE'

class FP_PG_PoserSettings(bpy.types.PropertyGroup):
    is_working: BoolProperty(name="Is Working", default=False)
    status_msg: StringProperty(name="Status Message", default="")

    target_mesh: PointerProperty(
        name="Figure Mesh",
        type=bpy.types.Object,
        poll=_filter_mesh,
        description="Target STL figure mesh to rig and pose",
    )
    rig_object: PointerProperty(
        name="Armature Rig",
        type=bpy.types.Object,
        poll=_filter_armature,
        description="Generated armature controlling the figure",
    )
    use_symmetry_x: BoolProperty(
        name="X-Axis Mirror",
        default=True,
        description="Mirror joint pin placement and pose rotations across X",
    )
    use_ik_handles: BoolProperty(
        name="IK Hands & Feet",
        default=True,
        description="Create IK target handles on wrists and ankles so dragging (G) a hand or foot bends the entire limb",
    )
    preserve_volume: BoolProperty(
        name="Preserve Joint Volume",
        default=True,
        description="Use Dual Quaternion skinning on the Armature modifier to prevent candy-wrapper joint collapse",
    )

def register():
    bpy.utils.register_class(FP_PG_PoserSettings)
    bpy.types.Scene.figure_poser_props = bpy.props.PointerProperty(type=FP_PG_PoserSettings)

def unregister():
    del bpy.types.Scene.figure_poser_props
    bpy.utils.unregister_class(FP_PG_PoserSettings)
