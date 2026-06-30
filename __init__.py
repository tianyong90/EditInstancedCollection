bl_info = {
    "name": "TY Edit Instance Collection",
    "author": "Tian Yong",
    "version": (1, 4),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Item / Right Click",
    "description": "Edit instances with safe render sync (Cycles/GPU), auto-focus and cleanup.",
    "category": "Object",
}

import bpy

# ------------------------------------------------------------------------
#    Helper Functions
# ------------------------------------------------------------------------

def setup_lighting(scene):
    """防止新场景全黑：复用原场景世界或创建默认灰色环境"""
    if bpy.context.scene.world:
        scene.world = bpy.context.scene.world
    else:
        world = bpy.data.worlds.new(name=f"TY_Edit_World")
        world.use_nodes = True
        bg = world.node_tree.nodes.get('Background')
        if bg:
            bg.inputs[0].default_value = (0.8, 0.8, 0.8, 1) # 亮灰色
            bg.inputs[1].default_value = 1.0
        scene.world = world

def focus_view(context, scene):
    """在新场景中自动对齐视角 (View All + Center)"""
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region:
                with context.temp_override(area=area, region=region, scene=scene):
                    bpy.ops.view3d.view_all(center=True)
                break

def sync_render_settings(source_scene, target_scene):
    """
    安全地将主场景的渲染设置同步到编辑场景。
    使用 hasattr 检查属性是否存在，防止因 Blender 版本 API 变动导致崩溃。
    """
    # 1. 同步渲染引擎
    target_scene.render.engine = source_scene.render.engine
    
    # 2. 如果是 Cycles，同步关键设置
    if source_scene.render.engine == 'CYCLES':
        # 尝试同步常用属性，如果属性不存在则跳过，不报错
        cycles_attrs = [
            'device',               # CPU / GPU
            'feature_set',          # Supported / Experimental (可能被移除)
            'preview_samples',      # 预览采样
            'use_preview_denoising',# 预览降噪
            'shading_system'        # OSL 等
        ]
        
        for attr in cycles_attrs:
            # 只有当源场景和目标场景都有这个属性时才同步
            if hasattr(source_scene.cycles, attr) and hasattr(target_scene.cycles, attr):
                try:
                    setattr(target_scene.cycles, attr, getattr(source_scene.cycles, attr))
                except Exception:
                    pass # 即使属性存在，如果赋值失败也忽略，保证不崩溃

    # 3. 同步色彩管理 (Color Management)
    # 这对材质预览至关重要 (Filmic/AgX)
    try:
        target_scene.view_settings.view_transform = source_scene.view_settings.view_transform
        target_scene.view_settings.look = source_scene.view_settings.look
        target_scene.view_settings.exposure = source_scene.view_settings.exposure
        target_scene.view_settings.gamma = source_scene.view_settings.gamma
    except Exception:
        pass # 安全防护

# ------------------------------------------------------------------------
#    Operators
# ------------------------------------------------------------------------

class TY_OT_EditInstance(bpy.types.Operator):
    """Edit this collection instance in a new scene"""
    bl_idname = "ty.edit_instance"
    bl_label = "Edit Collection Instance"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.is_instancer and obj.instance_type == 'COLLECTION' and obj.instance_collection

    def execute(self, context):
        main_scene = context.scene
        obj = context.active_object
        target_collection = obj.instance_collection
        
        # 1. 创建或获取编辑场景
        new_scene_name = f"Edit_{target_collection.name}"
        
        if new_scene_name in bpy.data.scenes:
            new_scene = bpy.data.scenes[new_scene_name]
        else:
            new_scene = bpy.data.scenes.new(name=new_scene_name)
            if target_collection.name not in new_scene.collection.children:
                new_scene.collection.children.link(target_collection)
            setup_lighting(new_scene)

        # 2. 安全同步渲染设置
        sync_render_settings(main_scene, new_scene)

        # 3. 记录父场景名称
        new_scene["ty_parent_scene"] = main_scene.name
        
        # 4. 切换场景
        context.window.scene = new_scene
        
        # 5. 选中所有物体
        for o in new_scene.objects:
            o.select_set(True)
        
        # 6. 自动聚焦
        focus_view(context, new_scene)
        
        return {'FINISHED'}

class TY_OT_ReturnMain(bpy.types.Operator):
    """Return to the main scene and cleanup"""
    bl_idname = "ty.return_main"
    bl_label = "Return to Main Scene"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        current_scene = context.scene
        parent_scene_name = current_scene.get("ty_parent_scene")
        
        if parent_scene_name and parent_scene_name in bpy.data.scenes:
            context.window.scene = bpy.data.scenes[parent_scene_name]
            bpy.data.scenes.remove(current_scene)
        else:
            self.report({'WARNING'}, "Parent scene not found.")
            
        return {'FINISHED'}

# ------------------------------------------------------------------------
#    UI: N-Panel & Context Menu
# ------------------------------------------------------------------------

class TY_PT_EditInstancePanel(bpy.types.Panel):
    """Creates a Panel in the Item tab"""
    bl_label = "Instance Tools"
    bl_idname = "TY_PT_edit_instance"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Item"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        is_instance = obj and obj.is_instancer and obj.instance_type == 'COLLECTION'
        is_edit_scene = context.scene.get("ty_parent_scene") is not None
        return is_instance or is_edit_scene

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        scene = context.scene

        if obj and obj.is_instancer and obj.instance_type == 'COLLECTION':
            col = layout.column(align=True)
            col.label(text=f"Target: {obj.instance_collection.name}", icon='OUTLINER_COLLECTION')
            col.operator("ty.edit_instance", text="Edit Collection Instance", icon='EDITMODE_HLT')
        
        if scene.get("ty_parent_scene"):
            if obj is None or (not obj.is_instancer):
                layout.separator()
            box = layout.box()
            box.label(text="Editing Mode Active", icon='SCENE_DATA')
            box.operator("ty.return_main", text="Return to Main Scene", icon='LOOP_BACK')

def draw_context_menu(self, context):
    if context.active_object and context.active_object.is_instancer and context.active_object.instance_type == 'COLLECTION':
        layout = self.layout
        layout.separator()
        layout.operator("ty.edit_instance", text="Edit Collection Instance", icon='EDITMODE_HLT')
        layout.separator()

# ------------------------------------------------------------------------
#    Registration
# ------------------------------------------------------------------------

classes = (
    TY_OT_EditInstance,
    TY_OT_ReturnMain,
    TY_PT_EditInstancePanel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_object_context_menu.append(draw_context_menu)

def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)
    bpy.types.VIEW3D_MT_object_context_menu.remove(draw_context_menu)

if __name__ == "__main__":
    register()