bl_info = {
    "name": "TY Edit Instance Collection",
    "author": "Tian Yong",
    "version": (1, 7, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Item / Right Click",
    "description": "Edit collection instances in a temporary scene with safe return and cleanup.",
    "category": "Object",
}

import os

import bpy

if __package__:
    from .translations import TRANSLATIONS
else:
    from translations import TRANSLATIONS


# ------------------------------------------------------------------------
#    Constants
# ------------------------------------------------------------------------

TEMP_WORLD_FLAG = "ty_edit_instance_temporary_world"
TEMP_IMAGE_FLAG = "ty_edit_instance_temporary_image"
HDRI_RELATIVE_PATH = ("assets", "hdri", "studio_small_03_1k.exr")
SCENE_PROP_IS_EDIT = "ty_edit_instance_is_temporary"
SCENE_PROP_PARENT = "ty_edit_instance_parent_scene"
SCENE_PROP_TARGET = "ty_edit_instance_target_collection"
SCENE_PROP_SOURCE_OBJECT = "ty_edit_instance_source_object"
SCENE_PROP_VIEWPORT_OVERRIDDEN = "ty_edit_instance_viewport_overridden"
SCENE_PROP_PREVIOUS_SCENE_WORLD = "ty_edit_instance_previous_scene_world"
SCENE_PROP_PREVIOUS_SCENE_WORLD_RENDER = (
    "ty_edit_instance_previous_scene_world_render"
)
addon_keymaps = []


# ------------------------------------------------------------------------
#    Helper Functions
# ------------------------------------------------------------------------

def iface_(message):
    """按 Blender 当前界面语言翻译用户可见文本。"""
    return bpy.app.translations.pgettext_iface(message)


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


def get_hdri_path():
    """返回插件内置 HDRI 的绝对路径。"""
    return os.path.join(os.path.dirname(__file__), *HDRI_RELATIVE_PATH)


def find_loaded_image(filepath):
    """查找已经从同一路径加载的图像，避免嵌套编辑时重复占用内存。"""
    normalized_path = os.path.normcase(os.path.abspath(filepath))
    for image in bpy.data.images:
        image_path = bpy.path.abspath(image.filepath, library=image.library)
        if os.path.normcase(os.path.abspath(image_path)) == normalized_path:
            return image
    return None


def setup_hdri_world(target_scene):
    """创建使用插件内置 HDRI 的临时 World。"""
    filepath = get_hdri_path()
    if not os.path.isfile(filepath):
        raise RuntimeError(
            iface_("HDRI file not found: {filepath}").format(filepath=filepath)
        )

    image = find_loaded_image(filepath)
    if image is None:
        image = bpy.data.images.load(filepath, check_existing=True)
        image[TEMP_IMAGE_FLAG] = True

    world = bpy.data.worlds.new(name="TY_Edit_HDRI_World")
    world[TEMP_WORLD_FLAG] = True
    world.use_nodes = True

    try:
        nodes = world.node_tree.nodes
        links = world.node_tree.links
        # 默认节点名称会随界面语言本地化，不能用 "Background" 等名称查找。
        # 直接重建固定的三节点结构，确保所有语言环境下连接结果一致。
        nodes.clear()
        environment = nodes.new('ShaderNodeTexEnvironment')
        environment.name = "TY Edit Instance HDRI"
        environment.label = "Studio Small 03 (1K)"
        environment.image = image
        environment.location = (-600.0, 0.0)

        background = nodes.new('ShaderNodeBackground')
        background.location = (-260.0, 0.0)
        background.inputs[1].default_value = 1.0

        output = nodes.new('ShaderNodeOutputWorld')
        output.location = (40.0, 0.0)

        # 使用 socket 索引避开本地化名称；Blender 5 的 new() 顺序为输入、输出。
        links.new(background.inputs[0], environment.outputs[0])
        links.new(output.inputs[0], background.outputs[0])

        if (
            not background.inputs[0].is_linked
            or background.inputs[0].links[0].from_node != environment
            or not output.inputs[0].is_linked
            or output.inputs[0].links[0].from_node != background
        ):
            raise RuntimeError(
                iface_("Failed to connect the HDRI world node tree")
            )

        target_scene.world = world
    except (AttributeError, KeyError, RuntimeError, TypeError, ValueError):
        bpy.data.worlds.remove(world)
        if (
            image.get(TEMP_IMAGE_FLAG, False)
            and image.users == 0
            and image.name in bpy.data.images
        ):
            bpy.data.images.remove(image)
        raise


def cleanup_temporary_environment(world):
    """清理临时 World 和无用户 Image，但保留插件目录中的 HDRI 文件。"""
    if not world or not world.get(TEMP_WORLD_FLAG, False):
        return

    image = next(
        (
            node.image
            for node in world.node_tree.nodes
            if node.bl_idname == 'ShaderNodeTexEnvironment' and node.image
        ),
        None,
    )

    if world.users == 0 and world.name in bpy.data.worlds:
        bpy.data.worlds.remove(world)

    if (
        image
        and image.get(TEMP_IMAGE_FLAG, False)
        and image.users == 0
        and image.name in bpy.data.images
    ):
        bpy.data.images.remove(image)


def get_view3d_shading(context):
    """取得调用区域的视口着色设置，必要时回退到当前窗口首个 3D 视图。"""
    space = context.space_data
    if isinstance(space, bpy.types.SpaceView3D):
        return space.shading

    window = context.window
    screen = window.screen if window else None
    if screen:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                return area.spaces.active.shading
    return None


def enable_hdri_preview(context, edit_scene):
    """临时启用 Scene World，使材质预览和渲染预览都使用内置 HDRI。"""
    shading = get_view3d_shading(context)
    if not shading:
        return

    setattr(edit_scene, SCENE_PROP_PREVIOUS_SCENE_WORLD, shading.use_scene_world)
    setattr(
        edit_scene,
        SCENE_PROP_PREVIOUS_SCENE_WORLD_RENDER,
        shading.use_scene_world_render,
    )
    setattr(edit_scene, SCENE_PROP_VIEWPORT_OVERRIDDEN, True)
    shading.use_scene_world = True
    shading.use_scene_world_render = True


def restore_viewport_world(context, edit_scene):
    """返回时恢复进入编辑场景前的 Scene World 开关。"""
    if not getattr(edit_scene, SCENE_PROP_VIEWPORT_OVERRIDDEN, False):
        return

    shading = get_view3d_shading(context)
    if not shading:
        return

    shading.use_scene_world = getattr(
        edit_scene,
        SCENE_PROP_PREVIOUS_SCENE_WORLD,
        False,
    )
    shading.use_scene_world_render = getattr(
        edit_scene,
        SCENE_PROP_PREVIOUS_SCENE_WORLD_RENDER,
        False,
    )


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
    bl_description = "Edit this collection instance. Shortcut: Ctrl Alt I"
    bl_translation_context = "*"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        target_collection = get_instance_collection(context)
        if not target_collection:
            cls.poll_message_set(
                iface_("Active object is not a collection instance")
            )
            return False
        if not target_collection.is_editable:
            cls.poll_message_set(
                iface_(
                    "Linked collection is not editable; "
                    "create a Library Override first"
                )
            )
            return False
        return context.window is not None

    def execute(self, context):
        source_scene = context.scene
        source_object = context.active_object
        target_collection = get_instance_collection(context)

        if not target_collection or not context.window:
            self.report(
                {'ERROR'},
                iface_("No editable collection instance is active."),
            )
            return {'CANCELLED'}

        if not target_collection.is_editable:
            self.report(
                {'ERROR'},
                iface_(
                    "The collection is linked and not editable. "
                    "Create a Library Override first."
                ),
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

            setup_hdri_world(edit_scene)
            warnings = sync_render_settings(source_scene, edit_scene)
            context.window.scene = edit_scene
            enable_hdri_preview(context, edit_scene)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            temporary_world = edit_scene.world
            restore_viewport_world(context, edit_scene)
            bpy.data.scenes.remove(edit_scene)
            cleanup_temporary_environment(temporary_world)
            self.report(
                {'ERROR'},
                iface_("Could not create edit scene: {error}").format(error=exc),
            )
            return {'CANCELLED'}

        selected = select_editable_objects(context.window)
        focus_view(context)

        if not selected:
            self.report(
                {'WARNING'},
                iface_("Edit scene contains no selectable objects."),
            )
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
    bl_description = (
        "Return to the parent scene. Shortcut: Ctrl Alt I"
    )
    bl_translation_context = "*"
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
            self.report(
                {'ERROR'},
                iface_("No scene is available to return to."),
            )
            return {'CANCELLED'}

        source_object = getattr(edit_scene, SCENE_PROP_SOURCE_OBJECT, None)
        temporary_world = edit_scene.world

        restore_viewport_world(context, edit_scene)

        # Scene 可能显示在多个 Blender 窗口中；删除前必须先把所有窗口切走。
        for window in context.window_manager.windows:
            if window.scene == edit_scene:
                window.scene = return_scene

        restore_source_selection(context.window, source_object)
        bpy.data.scenes.remove(edit_scene)
        cleanup_temporary_environment(temporary_world)

        return {'FINISHED'}


class TY_OT_ToggleInstanceEdit(bpy.types.Operator):
    """Edit the active collection instance, or return from its edit scene"""
    bl_idname = "ty.toggle_instance_edit"
    bl_label = "Edit / Return Collection Instance"
    bl_description = (
        "Edit or return from collection instance editing. Shortcut: Ctrl Alt I"
    )
    bl_translation_context = "*"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.window and getattr(context.scene, SCENE_PROP_IS_EDIT, False):
            return True
        return TY_OT_EditInstance.poll(context)

    def execute(self, context):
        if getattr(context.scene, SCENE_PROP_IS_EDIT, False):
            return bpy.ops.ty.return_main()
        return bpy.ops.ty.edit_instance()


# ------------------------------------------------------------------------
#    UI: N-Panel & Context Menu
# ------------------------------------------------------------------------

class TY_PT_EditInstancePanel(bpy.types.Panel):
    """Collection instance editing tools in the Item tab"""
    bl_label = "Instance Tools"
    bl_description = "Collection instance editing tools in the Item tab"
    bl_translation_context = "*"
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
                text=iface_("Target: {name}").format(
                    name=target_collection.name
                ),
                icon='OUTLINER_COLLECTION',
            )
            column.operator(
                "ty.edit_instance",
                text=iface_("Edit Collection Instance"),
                icon='EDITMODE_HLT',
            )

            if not target_collection.is_editable:
                column.label(
                    text=iface_("Library Override required"),
                    icon='LIBRARY_DATA_OVERRIDE',
                )

        if getattr(context.scene, SCENE_PROP_IS_EDIT, False):
            if target_collection:
                layout.separator()
            box = layout.box()
            box.label(
                text=iface_("Editing Mode Active"),
                icon='SCENE_DATA',
            )

            edited_collection = getattr(context.scene, SCENE_PROP_TARGET, None)
            if edited_collection:
                box.label(text=edited_collection.name, icon='OUTLINER_COLLECTION')

            box.operator(
                "ty.return_main",
                text=iface_("Return to Parent Scene"),
                icon='LOOP_BACK',
            )


def draw_context_menu(self, context):
    if not get_instance_collection(context):
        return

    layout = self.layout
    layout.separator()
    layout.operator(
        "ty.edit_instance",
        text=iface_("Edit Collection Instance"),
        icon='EDITMODE_HLT',
    )


# ------------------------------------------------------------------------
#    Registration
# ------------------------------------------------------------------------

classes = (
    TY_OT_EditInstance,
    TY_OT_ReturnMain,
    TY_OT_ToggleInstanceEdit,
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
    setattr(
        bpy.types.Scene,
        SCENE_PROP_VIEWPORT_OVERRIDDEN,
        bpy.props.BoolProperty(
            name="TY Viewport World Overridden",
            default=False,
            options={'HIDDEN'},
        ),
    )
    setattr(
        bpy.types.Scene,
        SCENE_PROP_PREVIOUS_SCENE_WORLD,
        bpy.props.BoolProperty(
            name="TY Previous Scene World",
            default=False,
            options={'HIDDEN'},
        ),
    )
    setattr(
        bpy.types.Scene,
        SCENE_PROP_PREVIOUS_SCENE_WORLD_RENDER,
        bpy.props.BoolProperty(
            name="TY Previous Render Scene World",
            default=False,
            options={'HIDDEN'},
        ),
    )


def unregister_scene_properties():
    for attr in (
        SCENE_PROP_PREVIOUS_SCENE_WORLD_RENDER,
        SCENE_PROP_PREVIOUS_SCENE_WORLD,
        SCENE_PROP_VIEWPORT_OVERRIDDEN,
        SCENE_PROP_SOURCE_OBJECT,
        SCENE_PROP_TARGET,
        SCENE_PROP_PARENT,
        SCENE_PROP_IS_EDIT,
    ):
        if hasattr(bpy.types.Scene, attr):
            delattr(bpy.types.Scene, attr)


def register_keymaps():
    key_config = bpy.context.window_manager.keyconfigs.addon
    if not key_config:
        return

    keymap = key_config.keymaps.new(name='3D View', space_type='VIEW_3D')
    keymap_item = keymap.keymap_items.new(
        "ty.toggle_instance_edit",
        type='I',
        value='PRESS',
        ctrl=True,
        alt=True,
    )
    addon_keymaps.append((keymap, keymap_item))


def unregister_keymaps():
    for keymap, keymap_item in addon_keymaps:
        keymap.keymap_items.remove(keymap_item)
    addon_keymaps.clear()


def register():
    bpy.app.translations.register(__name__, TRANSLATIONS)
    register_scene_properties()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_object_context_menu.append(draw_context_menu)
    register_keymaps()


def unregister():
    unregister_keymaps()
    bpy.types.VIEW3D_MT_object_context_menu.remove(draw_context_menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    unregister_scene_properties()
    bpy.app.translations.unregister(__name__)


if __name__ == "__main__":
    register()
