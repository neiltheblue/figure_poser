import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Vector

from .utils import (
    ensure_single_user_and_apply_scale,
    frame_object_in_viewport,
    update_ui_progress,
)

PIN_COLLECTION_NAME = "FP_Joint_Pins"

# Normalized (x_frac_of_width, y_frac_of_depth, z_frac_of_height) relative to figure bounding box
DEFAULT_JOINT_LAYOUT = {
    "Pelvis": (0.0, 0.0, 0.50),
    "Spine": (0.0, 0.0, 0.62),
    "Chest": (0.0, 0.0, 0.74),
    "Neck": (0.0, 0.0, 0.84),
    "Head_Top": (0.0, 0.0, 0.97),
    "Shoulder.L": (0.14, 0.0, 0.80),
    "Elbow.L": (0.28, 0.02, 0.65),
    "Wrist.L": (0.40, 0.0, 0.52),
    "Shoulder.R": (-0.14, 0.0, 0.80),
    "Elbow.R": (-0.28, 0.02, 0.65),
    "Wrist.R": (-0.40, 0.0, 0.52),
    "Hip.L": (0.09, 0.0, 0.49),
    "Knee.L": (0.10, -0.02, 0.27),
    "Ankle.L": (0.10, 0.02, 0.05),
    "Hip.R": (-0.09, 0.0, 0.49),
    "Knee.R": (-0.10, -0.02, 0.27),
    "Ankle.R": (-0.10, 0.02, 0.05),
}

def _remove_pin_collection():
    col = bpy.data.collections.get(PIN_COLLECTION_NAME)
    if col is not None:
        for obj in list(col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(col)

class FP_OT_ClearScene(bpy.types.Operator):
    bl_idname = "scene.fp_clear_scene"
    bl_label = "Clear Scene"
    bl_description = "Delete all objects, armatures, pins, and meshes in the scene"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return not context.scene.figure_poser_props.is_working

    def execute(self, context):
        props = context.scene.figure_poser_props
        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        _remove_pin_collection()
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in list(bpy.data.meshes):
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for arm in list(bpy.data.armatures):
            if arm.users == 0:
                bpy.data.armatures.remove(arm)
        props.target_mesh = None
        props.rig_object = None
        self.report({'INFO'}, "Scene cleared.")
        return {'FINISHED'}

class FP_OT_LoadSTL(bpy.types.Operator, ImportHelper):
    bl_idname = "import_mesh.fp_load_stl"
    bl_label = "Load STL"
    bl_description = "Import an STL figure, ground it at Z=0, and frame it"
    bl_options = {'REGISTER', 'UNDO'}

    filename_ext = ".stl"
    filter_glob: StringProperty(default="*.stl;*.STL", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return not context.scene.figure_poser_props.is_working

    def execute(self, context):
        props = context.scene.figure_poser_props
        wm = context.window_manager
        props.is_working = True
        wm.progress_begin(0.0, 1.0)
        try:
            update_ui_progress(context, wm, "Importing STL figure...", 0.30)
            if context.active_object and context.active_object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.ops.object.select_all(action='DESELECT')

            if hasattr(bpy.ops.wm, "stl_import"):
                bpy.ops.wm.stl_import(filepath=self.filepath)
            else:
                bpy.ops.import_mesh.stl(filepath=self.filepath)

            imported = context.selected_objects
            if not imported:
                self.report({'WARNING'}, "No mesh found in STL file.")
                return {'CANCELLED'}

            update_ui_progress(context, wm, "Grounding & framing figure...", 0.75)
            obj = imported[0]
            context.view_layer.objects.active = obj
            ensure_single_user_and_apply_scale(obj)

            bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
            min_z = min((obj.matrix_world @ v.co).z for v in obj.data.vertices)
            obj.location = (0.0, 0.0, obj.location.z - min_z)
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

            props.target_mesh = obj
            frame_object_in_viewport(context, obj)
            self.report({'INFO'}, f"Loaded '{obj.name}'")
            return {'FINISHED'}
        finally:
            wm.progress_end()
            props.is_working = False
            props.status_msg = ""

class FP_OT_SpawnJointPins(bpy.types.Operator):
    bl_idname = "object.fp_spawn_joint_pins"
    bl_label = "1. Place Joint Pins"
    bl_description = "Spawn draggable joint pins scaled to the figure so you can align shoulders, elbows, knees, and spine"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        target = props.target_mesh or (context.active_object if context.active_object and context.active_object.type == 'MESH' else None)
        return target is not None and not props.is_working

    def execute(self, context):
        props = context.scene.figure_poser_props
        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        target = props.target_mesh
        if target is None and context.active_object and context.active_object.type == 'MESH':
            target = context.active_object
            props.target_mesh = target

        ensure_single_user_and_apply_scale(target)
        _remove_pin_collection()

        pin_col = bpy.data.collections.new(PIN_COLLECTION_NAME)
        context.scene.collection.children.link(pin_col)

        bbox = [target.matrix_world @ Vector(c) for c in target.bound_box]
        min_v = Vector((min(v.x for v in bbox), min(v.y for v in bbox), min(v.z for v in bbox)))
        max_v = Vector((max(v.x for v in bbox), max(v.y for v in bbox), max(v.z for v in bbox)))
        size = max_v - min_v
        cx = (min_v.x + max_v.x) * 0.5
        cy = (min_v.y + max_v.y) * 0.5
        pin_radius = max(size.z * 0.028, 0.008)

        for joint_name, (fx, fy, fz) in DEFAULT_JOINT_LAYOUT.items():
            pos = Vector((
                cx + fx * size.x,
                cy + fy * size.y,
                min_v.z + fz * size.z,
            ))
            pin = bpy.data.objects.new(f"Pin_{joint_name}", None)
            pin.empty_display_type = 'SPHERE'
            pin.empty_display_size = pin_radius
            pin.location = pos
            pin.show_in_front = True
            pin.show_name = True
            pin["fp_joint_name"] = joint_name
            pin_col.objects.link(pin)

        # Automatically turn on viewport overlays & X-Ray so pins inside the figure are immediately visible
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.overlay.show_overlays = True
                        space.shading.show_xray = True
                        space.shading.xray_alpha = 0.45

        bpy.ops.object.select_all(action='DESELECT')
        first_pin = pin_col.objects[0]
        first_pin.select_set(True)
        context.view_layer.objects.active = first_pin

        self.report({'INFO'}, "Joint Pins spawned! Drag (G) the spheres to match your figure's joints, then click Build & Bind Rig.")
        return {'FINISHED'}

class FP_OT_BuildAndBindRig(bpy.types.Operator):
    bl_idname = "armature.fp_build_and_bind_rig"
    bl_label = "2. Build & Bind Rig"
    bl_description = "Build a humanoid armature from the Joint Pins, bind with Automatic Weights, and enter Pose Mode"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        col = bpy.data.collections.get(PIN_COLLECTION_NAME)
        return (
            props.target_mesh is not None
            and col is not None
            and len(col.objects) > 0
            and not props.is_working
        )

    def execute(self, context):
        props = context.scene.figure_poser_props
        wm = context.window_manager
        target = props.target_mesh
        pin_col = bpy.data.collections.get(PIN_COLLECTION_NAME)

        props.is_working = True
        wm.progress_begin(0.0, 1.0)

        try:
            update_ui_progress(context, wm, "Reading joint pin positions...", 0.15)
            if context.active_object and context.active_object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

            joints = {}
            for obj in pin_col.objects:
                jname = obj.get("fp_joint_name")
                if jname:
                    joints[jname] = obj.matrix_world.translation.copy()

            # Remove any previous rig
            if props.rig_object and props.rig_object.name in bpy.data.objects:
                old_arm = props.rig_object.data
                bpy.data.objects.remove(props.rig_object, do_unlink=True)
                if old_arm and old_arm.users == 0:
                    bpy.data.armatures.remove(old_arm)
                props.rig_object = None

            # Remove existing Armature modifiers on target
            for mod in list(target.modifiers):
                if mod.type == 'ARMATURE':
                    target.modifiers.remove(mod)
            target.vertex_groups.clear()

            update_ui_progress(context, wm, "Constructing armature bones...", 0.35)
            arm_data = bpy.data.armatures.new("Figure_Poser_Armature")
            arm_obj = bpy.data.objects.new("Figure_Poser_Rig", arm_data)
            arm_obj.show_in_front = True
            arm_data.display_type = 'OCTAHEDRAL'
            context.scene.collection.objects.link(arm_obj)

            bpy.ops.object.select_all(action='DESELECT')
            arm_obj.select_set(True)
            context.view_layer.objects.active = arm_obj
            bpy.ops.object.mode_set(mode='EDIT')

            eb = arm_data.edit_bones

            def add_bone(name, head, tail, parent=None, connect=False):
                b = eb.new(name)
                b.head = head
                if (tail - head).length < 1e-5:
                    tail = head + Vector((0.0, 0.0, 0.02))
                b.tail = tail
                if parent is not None:
                    b.parent = parent
                    b.use_connect = connect
                return b

            # Spine & Head chain
            b_pelvis = add_bone("Pelvis", joints["Pelvis"], joints["Spine"])
            b_spine = add_bone("Spine", joints["Spine"], joints["Chest"], parent=b_pelvis, connect=True)
            b_chest = add_bone("Chest", joints["Chest"], joints["Neck"], parent=b_spine, connect=True)
            b_head = add_bone("Head", joints["Neck"], joints["Head_Top"], parent=b_chest, connect=True)

            use_ik = props.use_ik_handles

            # Arms (.L and .R)
            for side in ("L", "R"):
                sh = joints[f"Shoulder.{side}"]
                el = joints[f"Elbow.{side}"]
                wr = joints[f"Wrist.{side}"]
                hand_dir = (wr - el).normalized() if (wr - el).length > 1e-5 else Vector((0.05 if side == "L" else -0.05, 0.0, 0.0))
                hand_tip = wr + hand_dir * max((wr - el).length * 0.35, 0.02)

                b_uarm = add_bone(f"UpperArm.{side}", sh, el, parent=b_chest, connect=False)
                b_farm = add_bone(f"Forearm.{side}", el, wr, parent=b_uarm, connect=True)
                add_bone(f"Hand.{side}", wr, hand_tip, parent=b_farm, connect=True)

                if use_ik:
                    ik_hand = add_bone(f"IK_Hand.{side}", wr, hand_tip, parent=None, connect=False)
                    ik_hand.use_deform = False

            # Legs (.L and .R)
            for side in ("L", "R"):
                hp = joints[f"Hip.{side}"]
                kn = joints[f"Knee.{side}"]
                an = joints[f"Ankle.{side}"]
                foot_tip = an + Vector((0.0, -max((hp - kn).length * 0.35, 0.03), 0.0))

                b_thigh = add_bone(f"Thigh.{side}", hp, kn, parent=b_pelvis, connect=False)
                b_shin = add_bone(f"Shin.{side}", kn, an, parent=b_thigh, connect=True)
                add_bone(f"Foot.{side}", an, foot_tip, parent=b_shin, connect=True)

                if use_ik:
                    ik_foot = add_bone(f"IK_Foot.{side}", an, foot_tip, parent=None, connect=False)
                    ik_foot.use_deform = False

            bpy.ops.object.mode_set(mode='OBJECT')

            # Hide pins now that the rig is built
            for p in pin_col.objects:
                p.hide_viewport = True

            update_ui_progress(context, wm, "Computing automatic weights (this may take a moment)...", 0.65)
            bpy.ops.object.select_all(action='DESELECT')
            target.select_set(True)
            arm_obj.select_set(True)
            context.view_layer.objects.active = arm_obj

            try:
                bpy.ops.object.parent_set(type='ARMATURE_AUTO')
            except RuntimeError:
                bpy.ops.object.parent_set(type='ARMATURE_ENVELOPE')

            for mod in target.modifiers:
                if mod.type == 'ARMATURE':
                    mod.use_deform_preserve_volume = props.preserve_volume

            props.rig_object = arm_obj

            update_ui_progress(context, wm, "Entering Pose Mode...", 0.92)
            bpy.ops.object.select_all(action='DESELECT')
            arm_obj.select_set(True)
            context.view_layer.objects.active = arm_obj
            bpy.ops.object.mode_set(mode='POSE')
            arm_obj.pose.use_mirror_x = props.use_symmetry_x

            if props.use_ik_handles:
                pb = arm_obj.pose.bones
                for side in ("L", "R"):
                    farm_pb = pb.get(f"Forearm.{side}")
                    hand_pb = pb.get(f"Hand.{side}")
                    if farm_pb is not None:
                        ik_con = farm_pb.constraints.new(type='IK')
                        ik_con.target = arm_obj
                        ik_con.subtarget = f"IK_Hand.{side}"
                        ik_con.chain_count = 2
                    if hand_pb is not None:
                        rot_con = hand_pb.constraints.new(type='COPY_ROTATION')
                        rot_con.target = arm_obj
                        rot_con.subtarget = f"IK_Hand.{side}"

                    shin_pb = pb.get(f"Shin.{side}")
                    foot_pb = pb.get(f"Foot.{side}")
                    if shin_pb is not None:
                        ik_con = shin_pb.constraints.new(type='IK')
                        ik_con.target = arm_obj
                        ik_con.subtarget = f"IK_Foot.{side}"
                        ik_con.chain_count = 2
                    if foot_pb is not None:
                        rot_con = foot_pb.constraints.new(type='COPY_ROTATION')
                        rot_con.target = arm_obj
                        rot_con.subtarget = f"IK_Foot.{side}"

                self.report({'INFO'}, "IK Rig bound! Select IK_Hand or IK_Foot bones and press G to drag limbs, or R to rotate.")
            else:
                self.report({'INFO'}, "FK Rig bound! Select any bone and press R to rotate.")
            return {'FINISHED'}
        finally:
            wm.progress_end()
            props.is_working = False
            props.status_msg = ""

class FP_OT_ApplyPoseToMesh(bpy.types.Operator):
    bl_idname = "object.fp_apply_pose_to_mesh"
    bl_label = "3. Apply Pose to Mesh"
    bl_description = "Bake the current pose permanently into the STL mesh and remove the temporary rig"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        return (
            props.target_mesh is not None
            and props.rig_object is not None
            and not props.is_working
        )

    def execute(self, context):
        props = context.scene.figure_poser_props
        wm = context.window_manager
        target = props.target_mesh
        rig = props.rig_object

        props.is_working = True
        wm.progress_begin(0.0, 1.0)

        try:
            update_ui_progress(context, wm, "Baking pose into figure mesh...", 0.35)
            if context.active_object and context.active_object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

            # Preserve world transform before unparenting
            world_mat = target.matrix_world.copy()
            target.parent = None
            target.matrix_world = world_mat

            bpy.ops.object.select_all(action='DESELECT')
            target.select_set(True)
            context.view_layer.objects.active = target

            for mod in list(target.modifiers):
                if mod.type == 'ARMATURE':
                    mod.use_deform_preserve_volume = props.preserve_volume
                    bpy.ops.object.modifier_apply(modifier=mod.name)

            target.vertex_groups.clear()

            update_ui_progress(context, wm, "Cleaning up rig and joint pins...", 0.75)
            if rig and rig.name in bpy.data.objects:
                arm_data = rig.data
                bpy.data.objects.remove(rig, do_unlink=True)
                if arm_data and arm_data.users == 0:
                    bpy.data.armatures.remove(arm_data)
            props.rig_object = None

            _remove_pin_collection()

            bpy.ops.object.select_all(action='DESELECT')
            target.select_set(True)
            context.view_layer.objects.active = target

            self.report({'INFO'}, f"Pose baked into '{target.name}'! Ready to Export Posed STL.")
            return {'FINISHED'}
        finally:
            wm.progress_end()
            props.is_working = False
            props.status_msg = ""

class FP_OT_TogglePoseBrush(bpy.types.Operator):
    bl_idname = "sculpt.fp_toggle_pose_brush"
    bl_label = "Quick Pose Brush"
    bl_description = "Switch to Sculpt Mode with the Pose brush ready to bend limbs directly"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object
        return obj is not None and obj.type == 'MESH' and not props.is_working

    def execute(self, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object

        if context.mode == 'SCULPT':
            bpy.ops.object.mode_set(mode='OBJECT')
            self.report({'INFO'}, "Returned to Object Mode.")
            return {'FINISHED'}

        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj
        ensure_single_user_and_apply_scale(obj)

        bpy.ops.object.mode_set(mode='SCULPT')
        obj.use_mesh_mirror_x = props.use_symmetry_x
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin_brush.Pose")
        except Exception:
            pass

        pose_brush = bpy.data.brushes.get("Pose")
        if pose_brush is not None and hasattr(pose_brush, "use_automasking_face_sets"):
            has_multi_fs = False
            fs_attr = obj.data.attributes.get(".sculpt_face_set")
            if fs_attr is not None and len(fs_attr.data) > 0:
                vals = [0] * len(fs_attr.data)
                fs_attr.data.foreach_get("value", vals)
                has_multi_fs = len(set(vals)) > 1
            pose_brush.use_automasking_face_sets = has_multi_fs
        self.report({'INFO'}, "Pose Brush active: drag limbs to bend (F = brush radius).")
        return {'FINISHED'}

class FP_OT_ExportSTL(bpy.types.Operator, ExportHelper):
    bl_idname = "export_mesh.fp_export_stl"
    bl_label = "Export Posed STL"
    bl_description = "Apply active pose modifiers and export the figure as a binary STL"
    bl_options = {'REGISTER', 'UNDO'}

    filename_ext = ".stl"
    filter_glob: StringProperty(default="*.stl;*.STL", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or (context.active_object if context.active_object and context.active_object.type == 'MESH' else None)
        return obj is not None and not props.is_working

    def invoke(self, context, event):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object
        if obj:
            safe_name = "".join(c if c.isalnum() or c in ("_", "-", ".") else "_" for c in obj.name)
            self.filepath = f"{safe_name}_posed.stl"
        return super().invoke(context, event)

    def execute(self, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object
        wm = context.window_manager
        props.is_working = True
        wm.progress_begin(0.0, 1.0)
        try:
            update_ui_progress(context, wm, "Writing posed STL...", 0.50)
            if context.active_object and context.active_object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            context.view_layer.objects.active = obj

            if hasattr(bpy.ops.wm, "stl_export"):
                bpy.ops.wm.stl_export(
                    filepath=self.filepath,
                    export_selected_objects=True,
                    use_mesh_modifiers=True,
                    ascii_format=False,
                )
            else:
                bpy.ops.export_mesh.stl(
                    filepath=self.filepath,
                    use_selection=True,
                    use_mesh_modifiers=True,
                    ascii=False,
                )
            self.report({'INFO'}, f"Exported posed STL to '{self.filepath}'")
            return {'FINISHED'}
        finally:
            wm.progress_end()
            props.is_working = False
            props.status_msg = ""

_is_syncing_pins = False

def _sync_joint_pins_mirror(scene, depsgraph):
    global _is_syncing_pins
    if _is_syncing_pins:
        return

    props = getattr(scene, "figure_poser_props", None)
    if props is None or not props.use_symmetry_x:
        return

    pin_col = bpy.data.collections.get(PIN_COLLECTION_NAME)
    if pin_col is None:
        return

    # Determine the X-axis mirror center (from target mesh bounds or world X=0)
    center_x = 0.0
    target = props.target_mesh
    if target is not None and target.name in bpy.data.objects:
        bbox = [target.matrix_world @ Vector(c) for c in target.bound_box]
        center_x = (min(v.x for v in bbox) + max(v.x for v in bbox)) * 0.5

    pin_map = {obj.get("fp_joint_name"): obj for obj in pin_col.objects if obj.get("fp_joint_name")}
    if not pin_map:
        return

    for update in depsgraph.updates:
        if not update.is_updated_transform:
            continue
        id_obj = getattr(update.id, "original", update.id)
        if not isinstance(id_obj, bpy.types.Object):
            continue
        jname = id_obj.get("fp_joint_name")
        if not jname:
            continue

        if jname.endswith(".L"):
            opp_name = jname[:-2] + ".R"
        elif jname.endswith(".R"):
            opp_name = jname[:-2] + ".L"
        else:
            continue

        opp_pin = pin_map.get(opp_name)
        if opp_pin is None:
            continue

        src_loc = id_obj.location
        mirrored_loc = Vector((2.0 * center_x - src_loc.x, src_loc.y, src_loc.z))
        if (opp_pin.location - mirrored_loc).length > 1e-6:
            _is_syncing_pins = True
            try:
                opp_pin.location = mirrored_loc
            finally:
                _is_syncing_pins = False

class FP_OT_ResetPose(bpy.types.Operator):
    bl_idname = "armature.fp_reset_pose"
    bl_label = "Reset Pose"
    bl_description = "Clear all bone movements and rotations back to the original rest pose"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        return (
            props.rig_object is not None
            and props.rig_object.name in bpy.data.objects
            and not props.is_working
        )

    def execute(self, context):
        rig = context.scene.figure_poser_props.rig_object
        prev_mode = context.mode

        if prev_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        bpy.ops.object.select_all(action='DESELECT')
        rig.select_set(True)
        context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode='POSE')

        for pbone in rig.pose.bones:
            pbone.location = (0.0, 0.0, 0.0)
            pbone.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            pbone.rotation_euler = (0.0, 0.0, 0.0)
            pbone.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
            pbone.scale = (1.0, 1.0, 1.0)

        context.view_layer.update()
        self.report({'INFO'}, "Pose reset to rest position.")
        return {'FINISHED'}

class FP_OT_AutoSegmentFaceSets(bpy.types.Operator):
    bl_idname = "sculpt.fp_auto_segment_face_sets"
    bl_label = "Auto-Segment Limbs (Face Sets)"
    bl_description = "Assign Torso, Head, Arms, and Legs to Sculpt Face Sets using 3D bone capsules (align Joint Pins first for best accuracy)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object
        return obj is not None and obj.type == 'MESH' and not props.is_working

    def execute(self, context):
        import bmesh
        from mathutils.geometry import intersect_point_line

        props = context.scene.figure_poser_props
        wm = context.window_manager
        obj = props.target_mesh or context.active_object

        props.is_working = True
        wm.progress_begin(0.0, 1.0)

        try:
            update_ui_progress(context, wm, "Building 3D limb capsules...", 0.20)
            if context.active_object and context.active_object.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            context.view_layer.objects.active = obj
            ensure_single_user_and_apply_scale(obj)

            mesh = obj.data
            bbox = [Vector(c) for c in obj.bound_box]
            min_v = Vector((min(v.x for v in bbox), min(v.y for v in bbox), min(v.z for v in bbox)))
            max_v = Vector((max(v.x for v in bbox), max(v.y for v in bbox), max(v.z for v in bbox)))
            size = max_v - min_v
            cx = (min_v.x + max_v.x) * 0.5
            cy = (min_v.y + max_v.y) * 0.5

            # Build joint dictionary in local mesh space from Joint Pins or default layout
            joints = {}
            pin_col = bpy.data.collections.get(PIN_COLLECTION_NAME)
            if pin_col is not None:
                inv_mat = obj.matrix_world.inverted()
                for p in pin_col.objects:
                    jname = p.get("fp_joint_name")
                    if jname:
                        joints[jname] = inv_mat @ p.matrix_world.translation

            for jname, (fx, fy, fz) in DEFAULT_JOINT_LAYOUT.items():
                if jname not in joints:
                    joints[jname] = Vector((
                        cx + fx * size.x,
                        cy + fy * size.y,
                        min_v.z + fz * size.z,
                    ))

            # Define anatomical 3D bone capsules: (face_set_id, seg_start, seg_end, radius_weight)
            # 1: Torso, 2: Head, 3: Left Arm, 4: Right Arm, 5: Left Leg, 6: Right Leg
            capsules = [
                (1, joints["Pelvis"], joints["Spine"], 1.35),
                (1, joints["Spine"], joints["Chest"], 1.45),
                (1, joints["Shoulder.L"], joints["Shoulder.R"], 1.25),
                (2, joints["Neck"], joints["Head_Top"], 1.15),
                (3, joints["Shoulder.L"], joints["Elbow.L"], 0.90),
                (3, joints["Elbow.L"], joints["Wrist.L"], 0.85),
                (4, joints["Shoulder.R"], joints["Elbow.R"], 0.90),
                (4, joints["Elbow.R"], joints["Wrist.R"], 0.85),
                (5, joints["Hip.L"], joints["Knee.L"], 0.95),
                (5, joints["Knee.L"], joints["Ankle.L"], 0.90),
                (6, joints["Hip.R"], joints["Knee.R"], 0.95),
                (6, joints["Knee.R"], joints["Ankle.R"], 0.90),
            ]

            def dist_to_segment(pt, a, b):
                ab = b - a
                len_sq = ab.length_squared
                if len_sq < 1e-10:
                    return (pt - a).length
                t = max(0.0, min(1.0, (pt - a).dot(ab) / len_sq))
                proj = a + ab * t
                return (pt - proj).length

            update_ui_progress(context, wm, "Classifying polygons by nearest 3D limb...", 0.50)
            num_polys = len(mesh.polygons)
            fs_values = [1] * num_polys
            for poly in mesh.polygons:
                c = poly.center
                best_id = 1
                best_score = 1e18
                for fs_id, a, b, weight in capsules:
                    d = dist_to_segment(c, a, b) / weight
                    if d < best_score:
                        best_score = d
                        best_id = fs_id
                fs_values[poly.index] = best_id

            # Smooth jagged boundary edges via 3 passes of majority-neighbor voting
            update_ui_progress(context, wm, "Smoothing limb boundary seams...", 0.72)
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bm.faces.ensure_lookup_table()
            face_nbrs = []
            for f in bm.faces:
                nbrs = [lf.index for e in f.edges for lf in e.link_faces if lf.index != f.index]
                face_nbrs.append(nbrs)
            bm.free()

            for _ in range(3):
                next_vals = list(fs_values)
                for fi, nbrs in enumerate(face_nbrs):
                    if not nbrs:
                        continue
                    counts = {}
                    for ni in nbrs:
                        v = fs_values[ni]
                        counts[v] = counts.get(v, 0) + 1
                    top_id = max(counts, key=counts.get)
                    if counts[top_id] > len(nbrs) * 0.5:
                        next_vals[fi] = top_id
                fs_values = next_vals

            fs_attr = mesh.attributes.get(".sculpt_face_set")
            if fs_attr is None:
                fs_attr = mesh.attributes.new(name=".sculpt_face_set", type='INT', domain='FACE')
            fs_attr.data.foreach_set("value", fs_values)
            mesh.update()

            update_ui_progress(context, wm, "Activating Face-Set Pose Brush...", 0.90)
            bpy.ops.object.mode_set(mode='SCULPT')
            obj.use_mesh_mirror_x = props.use_symmetry_x

            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    for space in area.spaces:
                        if space.type == 'VIEW_3D':
                            space.overlay.show_overlays = True
                            if hasattr(space.overlay, "show_sculpt_face_sets"):
                                space.overlay.show_sculpt_face_sets = True

            try:
                bpy.ops.wm.tool_set_by_id(name="builtin_brush.Pose")
            except Exception:
                pass

            pose_brush = bpy.data.brushes.get("Pose")
            if pose_brush is not None and hasattr(pose_brush, "use_automasking_face_sets"):
                pose_brush.use_automasking_face_sets = True

            self.report({'INFO'}, "Segmented limbs via 3D bone capsules! Tip: Use Draw Face Sets brush to touch up any border.")
            return {'FINISHED'}
        finally:
            wm.progress_end()
            props.is_working = False
            props.status_msg = ""

class FP_OT_ClearFaceSets(bpy.types.Operator):
    bl_idname = "sculpt.fp_clear_face_sets"
    bl_label = "Clear Face Sets"
    bl_description = "Reset all Sculpt Face Sets on the figure back to a single unified group"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object
        return obj is not None and obj.type == 'MESH' and not props.is_working

    def execute(self, context):
        props = context.scene.figure_poser_props
        obj = props.target_mesh or context.active_object

        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        fs_attr = obj.data.attributes.get(".sculpt_face_set")
        if fs_attr is not None:
            fs_attr.data.foreach_set("value", [1] * len(obj.data.polygons))
            obj.data.update()

        pose_brush = bpy.data.brushes.get("Pose")
        if pose_brush is not None and hasattr(pose_brush, "use_automasking_face_sets"):
            pose_brush.use_automasking_face_sets = False

        self.report({'INFO'}, "Face Sets cleared.")
        return {'FINISHED'}

classes = (
    FP_OT_ClearScene,
    FP_OT_LoadSTL,
    FP_OT_SpawnJointPins,
    FP_OT_BuildAndBindRig,
    FP_OT_ResetPose,
    FP_OT_ApplyPoseToMesh,
    FP_OT_AutoSegmentFaceSets,
    FP_OT_ClearFaceSets,
    FP_OT_TogglePoseBrush,
    FP_OT_ExportSTL,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    if _sync_joint_pins_mirror not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_sync_joint_pins_mirror)

def unregister():
    if _sync_joint_pins_mirror in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_sync_joint_pins_mirror)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
