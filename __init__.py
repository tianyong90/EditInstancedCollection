bl_info = {
    "name": "TY Edit Instance Collection",
    "author": "Tian Yong",
    "version": (1, 5, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Item / Right Click",
    "description": "Edit collection instances in a temporary scene with safe return and cleanup.",
    "category": "Object",
}

import bpy


# ------------------------------------------------------------------------
#    Constants
# ------------------------------------------------------------------------

TEMP_WORLD_FLAG = "ty_edit_instance_temporary_world"
SCENE_PROP_IS_EDIT = "ty_edit_instance_is_temporary"
SCENE_PROP_PARENT = "ty_edit_instance_parent_scene"
SCENE_PROP_TARGET = "ty_edit_instance_target_collection"
SCENE_PROP_SOURCE_OBJECT = "ty_edit_instance_source_object"


# ------------------------------------------------------------------------
#    Helper Functions
# ------------------------------------------------------------------------

def get_instance_collection(context):
    """返回当前活动对象引用的集合；不是集合实例时返回 None。"""
    obj = context.active_object
    if (
        obj
        and obj.is_instancer
        and obj.instance_type == 'COLLECTION'
        and obj.instance_collection
    ):
        return obj.instance_collection
    return None


def setup_world(source_scene, target_scene):
    """复用源场景 World；源场景没有 World 时创建可回收的灰色环境。"""
    if source_scene.world:
        target_scene.world = source_scene.world
        return

    world = bpy.data.worlds.new(name="TY_Edit_World")
    world[TEMP_WORLD_FLAG] = True
    world.use_nodes = True

    background = world.node_tree.nodes.get('Background')
    if background:
        background.inputs[0].default_value = (0.8, 0.8, 0.8, 1.0)
        background.inputs[1].default_value = 1.0

    target_scene.world = world


def cleanup_temporary_world(world):
    """删除已无用户的插件临时 World，避免反复进入后留下孤立数据。"""
    if (
        world
        and world.get(TEMP_WORLD_FLAG, False)
        and world.users == 0
        and world.name in bpy.data.worlds
    ):
        bpy.data.worlds.remove(world)


def sync_render_settings(source_scene, target_scene):
    """同步编辑预览需要的渲染和色彩管理设置，并返回未能同步的项目。"""
    warnings = []

    try:
        target_scene.render.engine = source_scene.render.engine
    except (AttributeError, TypeError, ValueError) as exc:
        warnings.append(f"render.engine ({exc})")

    if source_scene.render.engine == 'CYCLES':
        cycles_attrs = (
            'device',
            'feature_set',
            'preview_samples',
            'use_preview_denoising',
            'shading_system',
        )
        source_cycles = getattr(source_scene, "cycles", None)
        target_cycles = getattr(target_scene, "cycles", None)

        if source_cycles and target_cycles:
            for attr in cycles_attrs:
                if hasattr(source_cycles, attr) and hasattr(target_cycles, attr):
                    try:
                        setattr(target_cycles, attr, getattr(source_cycles, attr))
                    except (AttributeError, TypeError, ValueError) as exc:
                        warnings.append(f"cycles.{attr} ({exc})")

    color_groups = (
        (
            source_scene.view_settings,
            target_scene.view_settings,
            ('view_transform', 'look', 'exposure', 'gamma'),
            "view_settings",
        ),
        (
            source_scene.display_settings,
            target_scene.display_settings,
            ('display_device',),
            "display_settings",
        ),
        (
            source_scene.sequencer_colorspace_settings,
            target_scene.sequencer_colorspace_settings,
            ('name',),
            "sequencer_colorspace_settings",
        ),
    )

    for source, target, attrs, group_name in color_groups:
        for attr in attrs:
            if hasattr(source, attr) and hasattr(target, attr):
                try:
                    setattr(target, attr, getattr(source, attr))
                except (AttributeError, TypeError, ValueError) as exc:
                    warnings.append(f"{group_name}.{attr} ({exc})")

    return warnings


def select_editable_objects(window):
    """选择当前视图层中可见、可选择的对象，并设置一个活动对象。"""
    view_layer = window.view_layer
    selected = []

    for obj in view_layer.objects:
        try:
            obj.select_set(False, view_layer=view_layer)
            if obj.visible_get(view_layer=view_layer) and not obj.hide_select:
                obj.select_set(True, view_layer=view_layer)
                selected.append(obj)
        except RuntimeError:
            # 某些来自受限视图层的对象无法更改选择状态，跳过即可。
            continue

    view_layer.objects.active = selected[0] if selected else None
    return selected


def restore_source_selection(window, source_object):
    """返回父场景后重新选中原集合实例，保持操作连续性。"""
    view_layer = window.view_layer

    for obj in view_layer.objects:
        try:
            obj.select_set(False, view_layer=view_layer)
        except RuntimeError:
            continue

    if not source_object:
        view_layer.objects.active = None
        return

    visible_source = view_layer.objects.get(source_object.name)
    if visible_source != source_object:
        view_layer.objects.active = None
        return

    try:
        source_object.select_set(True, view_layer=view_layer)
        view_layer.objects.active = source_object
    except RuntimeError:
        view_layer.objects.active = None


def focus_view(context):
    """在当前窗口的首个 3D 视图中执行 View All。"""
    window = context.window
    screen = window.screen if window else None
    if not window or not screen:
        return False

    for area in screen.areas:
        if area.type != 'VIEW_3D':
            continue

        region = next((item for item in area.regions if item.type == 'WINDOW'), None)
        if not region:
            continue

        try:
            with context.temp_override(window=window, area=area, region=region):
                bpy.ops.view3d.view_all(center=True)
            return True
        except RuntimeError:
            return False

    return False


def find_return_scene(edit_scene):
    """优先返回记录的父场景；指针失效时寻找一个普通场景作为退路。"""
    parent_scene = getattr(edit_scene, SCENE_PROP_PARENT, None)
    if parent_scene and parent_scene.name in bpy.data.scenes:
        return parent_scene

    return next(
        (
            scene
            for scene in bpy.data.scenes
            if scene != edit_scene and not getattr(scene, SCENE_PROP_IS_EDIT, False)
        ),
        None,
    )


# ------------------------------------------------------------------------
#    Operators
# ------------------------------------------------------------------------

class TY_OT_EditInstance(bpy.types.Operator):
    """Edit this collection instance in a temporary scene"""
    bl_idname = "ty.edit_instance"
    bl_label = "Edit Collection Instance"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        target_collection = get_instance_collection(context)
        if not target_collection:
            cls.poll_message_set("Active object is not a collection instance")
            return False
        if not target_collection.is_editable:
            cls.poll_message_set(
                "Linked collection is not editable; create a Library Override first"
            )
            return False
        return context.window is not None

    def execute(self, context):
        source_scene = context.scene
        source_object = context.active_object
        target_collection = get_instance_collection(context)

        if not target_collection or not context.window:
            self.report({'ERROR'}, "No editable collection instance is active.")
            return {'CANCELLED'}

        if not target_collection.is_editable:
            self.report(
                {'ERROR'},
                "The collection is linked and not editable. Create a Library Override first.",
            )
            return {'CANCELLED'}

        # 每次进入都新建场景，避免同名用户场景和上次残留状态被误复用。
        edit_scene = bpy.data.scenes.new(name=f"TY_Edit_{target_collection.name}")
        try:
            edit_scene.collection.children.link(target_collection)
            setattr(edit_scene, SCENE_PROP_IS_EDIT, True)
            setattr(edit_scene, SCENE_PROP_PARENT, source_scene)
            setattr(edit_scene, SCENE_PROP_TARGET, target_collection)
            setattr(edit_scene, SCENE_PROP_SOURCE_OBJECT, source_object)

            setup_world(source_scene, edit_scene)
            warnings = sync_render_settings(source_scene, edit_scene)
            context.window.scene = edit_scene
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            temporary_world = edit_scene.world
            bpy.data.scenes.remove(edit_scene)
            cleanup_temporary_world(temporary_world)
            self.report({'ERROR'}, f"Could not create edit scene: {exc}")
            return {'CANCELLED'}

        selected = select_editable_objects(context.window)
        focus_view(context)

        if not selected:
            self.report({'WARNING'}, "Edit scene contains no selectable objects.")
        elif warnings:
            print(
                "[TY Edit Instance] Some preview settings were not synchronized: "
                + "; ".join(warnings)
            )

        return {'FINISHED'}


class TY_OT_ReturnMain(bpy.types.Operator):
    """Return to the parent scene and remove the temporary edit scene"""
    bl_idname = "ty.return_main"
    bl_label = "Return to Parent Scene"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(
            context.window
            and getattr(context.scene, SCENE_PROP_IS_EDIT, False)
        )

    def execute(self, context):
        edit_scene = context.scene
        return_scene = find_return_scene(edit_scene)

        if not return_scene:
            self.report({'ERROR'}, "No scene is available to return to.")
            return {'CANCELLED'}

        source_object = getattr(edit_scene, SCENE_PROP_SOURCE_OBJECT, None)
        temporary_world = edit_scene.world

        # Scene 可能显示在多个 Blender 窗口中；删除前必须先把所有窗口切走。
        for window in context.window_manager.windows:
            if window.scene == edit_scene:
                window.scene = return_scene

        restore_source_selection(context.window, source_object)
        bpy.data.scenes.remove(edit_scene)
        cleanup_temporary_world(temporary_world)

        return {'FINISHED'}


# ------------------------------------------------------------------------
#    UI: N-Panel & Context Menu
# ------------------------------------------------------------------------

class TY_PT_EditInstancePanel(bpy.types.Panel):
    """Collection instance editing tools in the Item tab"""
    bl_label = "Instance Tools"
    bl_idname = "TY_PT_edit_instance"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Item"

    @classmethod
    def poll(cls, context):
        return bool(
            get_instance_collection(context)
            or getattr(context.scene, SCENE_PROP_IS_EDIT, False)
        )

    def draw(self, context):
        layout = self.layout
        target_collection = get_instance_collection(context)

        if target_collection:
            column = layout.column(align=True)
            column.label(
                text=f"Target: {target_collection.name}",
                icon='OUTLINER_COLLECTION',
            )
            column.operator(
                "ty.edit_instance",
                text="Edit Collection Instance",
                icon='EDITMODE_HLT',
            )

            if not target_collection.is_editable:
                column.label(
                    text="Library Override required",
                    icon='LIBRARY_DATA_OVERRIDE',
                )

        if getattr(context.scene, SCENE_PROP_IS_EDIT, False):
            if target_collection:
                layout.separator()
            box = layout.box()
            box.label(text="Editing Mode Active", icon='SCENE_DATA')

            edited_collection = getattr(context.scene, SCENE_PROP_TARGET, None)
            if edited_collection:
                box.label(text=edited_collection.name, icon='OUTLINER_COLLECTION')

            box.operator(
                "ty.return_main",
                text="Return to Parent Scene",
                icon='LOOP_BACK',
            )


def draw_context_menu(self, context):
    if not get_instance_collection(context):
        return

    layout = self.layout
    layout.separator()
    layout.operator(
        "ty.edit_instance",
        text="Edit Collection Instance",
        icon='EDITMODE_HLT',
    )


# ------------------------------------------------------------------------
#    Registration
# ------------------------------------------------------------------------

classes = (
    TY_OT_EditInstance,
    TY_OT_ReturnMain,
    TY_PT_EditInstancePanel,
)


def register_scene_properties():
    """注册直接指向数据块的属性，场景或集合改名后引用仍然有效。"""
    setattr(
        bpy.types.Scene,
        SCENE_PROP_IS_EDIT,
        bpy.props.BoolProperty(
            name="TY Temporary Edit Scene",
            default=False,
            options={'HIDDEN'},
        ),
    )
    setattr(
        bpy.types.Scene,
        SCENE_PROP_PARENT,
        bpy.props.PointerProperty(
            name="TY Parent Scene",
            type=bpy.types.Scene,
            options={'HIDDEN'},
        ),
    )
    setattr(
        bpy.types.Scene,
        SCENE_PROP_TARGET,
        bpy.props.PointerProperty(
            name="TY Target Collection",
            type=bpy.types.Collection,
            options={'HIDDEN'},
        ),
    )
    setattr(
        bpy.types.Scene,
        SCENE_PROP_SOURCE_OBJECT,
        bpy.props.PointerProperty(
            name="TY Source Instance",
            type=bpy.types.Object,
            options={'HIDDEN'},
        ),
    )


def unregister_scene_properties():
    for attr in (
        SCENE_PROP_SOURCE_OBJECT,
        SCENE_PROP_TARGET,
        SCENE_PROP_PARENT,
        SCENE_PROP_IS_EDIT,
    ):
        if hasattr(bpy.types.Scene, attr):
            delattr(bpy.types.Scene, attr)


def register():
    register_scene_properties()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_object_context_menu.append(draw_context_menu)


def unregister():
    bpy.types.VIEW3D_MT_object_context_menu.remove(draw_context_menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    unregister_scene_properties()


if __name__ == "__main__":
    register()
