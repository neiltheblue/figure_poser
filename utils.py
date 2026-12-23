import bpy

def ensure_single_user_and_apply_scale(obj):
    if obj.data.users > 1:
        obj.data = obj.data.copy()

    sx, sy, sz = obj.scale
    if abs(sx - 1.0) > 1e-6 or abs(sy - 1.0) > 1e-6 or abs(sz - 1.0) > 1e-6:
        for v in obj.data.vertices:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
        obj.scale = (1.0, 1.0, 1.0)
        obj.data.update()

def frame_object_in_viewport(context, obj):
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            for region in area.regions:
                if region.type == 'WINDOW':
                    with context.temp_override(area=area, region=region):
                        bpy.ops.view3d.view_selected(use_all_regions=False)
                    break

def update_ui_progress(context, wm, message, step_fraction):
    context.scene.figure_poser_props.status_msg = message
    wm.progress_update(step_fraction)
    bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)
