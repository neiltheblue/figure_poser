import bpy

class FP_PT_FigurePoserPanel(bpy.types.Panel):
    bl_label = "Figure Poser"
    bl_idname = "FP_PT_figure_poser"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Figure Poser"

    def draw(self, context):
        layout = self.layout
        props = context.scene.figure_poser_props
        working = props.is_working

        if working:
            status_box = layout.box()
            status_box.alert = True
            status_box.label(text=props.status_msg or "Working...", icon='SORTTIME')

        box_scene = layout.box()
        box_scene.label(text="Scene & File", icon='FILE_3D')
        row = box_scene.row(align=True)
        row.operator("scene.fp_clear_scene", icon='TRASH')
        row.operator("import_mesh.fp_load_stl", icon='IMPORT')
        row.operator("export_mesh.fp_export_stl", icon='EXPORT')

        box_scene.prop(props, "target_mesh", text="Figure")

        if props.target_mesh is None:
            layout.label(text="Load or pick a figure mesh above.", icon='INFO')
            return

        layout.separator()

        # --- SECTION 1: Auto-Armature / Quick Limb Rigging ---
        box_rig = layout.box()
        box_rig.label(text="1. Quick Limb Rigging", icon='ARMATURE_DATA')

        col_opts = box_rig.column(align=True)
        col_opts.prop(props, "use_symmetry_x")
        col_opts.prop(props, "use_ik_handles")
        col_opts.prop(props, "preserve_volume")

        col_steps = box_rig.column(align=True)
        col_steps.scale_y = 1.25
        col_steps.operator("object.fp_spawn_joint_pins", icon='EMPTY_AXIS')
        col_steps.operator("armature.fp_build_and_bind_rig", icon='OUTLINER_OB_ARMATURE')
        row_bake = col_steps.row(align=True)
        row_bake.operator("armature.fp_reset_pose", icon='LOOP_BACK')
        row_bake.operator("object.fp_apply_pose_to_mesh", icon='CHECKMARK')

        if props.rig_object is not None:
            box_rig.label(text="Pose Mode: Select bone & press R to rotate", icon='INFO')

        layout.separator()

        # --- SECTION 2: Face Set / Mask-Based Limb Bender ---
        box_brush = layout.box()
        box_brush.label(text="2. Face-Set Limb Bender", icon='FACE_MAPS')

        row_fs = box_brush.row(align=True)
        row_fs.scale_y = 1.2
        row_fs.operator("sculpt.fp_auto_segment_face_sets", text="Auto-Segment Limbs", icon='MOD_EXPLODE')
        row_fs.operator("sculpt.fp_clear_face_sets", text="", icon='X')

        is_sculpt = context.mode == 'SCULPT'
        row_pose = box_brush.row()
        row_pose.scale_y = 1.25
        row_pose.operator(
            "sculpt.fp_toggle_pose_brush",
            text="Done Posing" if is_sculpt else "Quick Pose Brush",
            icon='POSE_HLT',
            depress=is_sculpt,
        )

def register():
    bpy.utils.register_class(FP_PT_FigurePoserPanel)

def unregister():
    bpy.utils.unregister_class(FP_PT_FigurePoserPanel)
