"""插件界面翻译数据。

英文是代码中的源语言；Blender 使用简体中文时应用下列翻译。
同时保留 zh_CN 键，以兼容使用旧语言代码的 Blender 版本。
"""


ZH_HANS = {
    ("*", "Edit Collection Instance"): "编辑集合实例",
    ("*", "Edit this collection instance. Shortcut: Ctrl Alt I"): "编辑此集合实例。快捷键：Ctrl Alt I",
    ("*", "Return to Parent Scene"): "返回上级场景",
    ("*", "Return to the parent scene. Shortcut: Ctrl Alt I"): "返回上级场景。快捷键：Ctrl Alt I",
    ("*", "Edit / Return Collection Instance"): "编辑 / 返回集合实例",
    (
        "*",
        "Edit or return from collection instance editing. Shortcut: Ctrl Alt I",
    ): "编辑或返回集合实例编辑。快捷键：Ctrl Alt I",
    ("*", "Instance Tools"): "实例工具",
    ("*", "Collection instance editing tools in the Item tab"): "位于项目侧栏的集合实例编辑工具",
    ("*", "Target: {name}"): "目标：{name}",
    ("*", "Library Override required"): "需要库覆盖",
    ("*", "Editing Mode Active"): "集合编辑模式已启用",
    ("*", "Active object is not a collection instance"): "活动物体不是集合实例",
    (
        "*",
        "Linked collection is not editable; create a Library Override first",
    ): "链接的集合不可编辑；请先创建库覆盖",
    ("*", "No editable collection instance is active."): "当前没有活动的可编辑集合实例。",
    (
        "*",
        "The collection is linked and not editable. Create a Library Override first.",
    ): "该集合来自外部链接且不可编辑，请先创建库覆盖。",
    ("*", "Could not create edit scene: {error}"): "无法创建编辑场景：{error}",
    ("*", "Edit scene contains no selectable objects."): "编辑场景中没有可选择的物体。",
    ("*", "No scene is available to return to."): "没有可返回的场景。",
    ("*", "HDRI file not found: {filepath}"): "找不到 HDRI 文件：{filepath}",
    ("*", "Failed to connect the HDRI world node tree"): "无法连接 HDRI 世界节点树",
}


ZH_HANT = {
    ("*", "Edit Collection Instance"): "編輯集合實例",
    ("*", "Edit this collection instance. Shortcut: Ctrl Alt I"): "編輯此集合實例。快捷鍵：Ctrl Alt I",
    ("*", "Return to Parent Scene"): "返回上層場景",
    ("*", "Return to the parent scene. Shortcut: Ctrl Alt I"): "返回上層場景。快捷鍵：Ctrl Alt I",
    ("*", "Edit / Return Collection Instance"): "編輯 / 返回集合實例",
    (
        "*",
        "Edit or return from collection instance editing. Shortcut: Ctrl Alt I",
    ): "編輯或返回集合實例編輯。快捷鍵：Ctrl Alt I",
    ("*", "Instance Tools"): "實例工具",
    ("*", "Collection instance editing tools in the Item tab"): "位於項目側欄的集合實例編輯工具",
    ("*", "Target: {name}"): "目標：{name}",
    ("*", "Library Override required"): "需要資料庫覆寫",
    ("*", "Editing Mode Active"): "集合編輯模式已啟用",
    ("*", "Active object is not a collection instance"): "作用中物件不是集合實例",
    (
        "*",
        "Linked collection is not editable; create a Library Override first",
    ): "連結的集合無法編輯；請先建立資料庫覆寫",
    ("*", "No editable collection instance is active."): "目前沒有作用中的可編輯集合實例。",
    (
        "*",
        "The collection is linked and not editable. Create a Library Override first.",
    ): "該集合來自外部連結且無法編輯，請先建立資料庫覆寫。",
    ("*", "Could not create edit scene: {error}"): "無法建立編輯場景：{error}",
    ("*", "Edit scene contains no selectable objects."): "編輯場景中沒有可選取的物件。",
    ("*", "No scene is available to return to."): "沒有可返回的場景。",
    ("*", "HDRI file not found: {filepath}"): "找不到 HDRI 檔案：{filepath}",
    ("*", "Failed to connect the HDRI world node tree"): "無法連接 HDRI 世界節點樹",
}


TRANSLATIONS = {
    "zh_HANS": ZH_HANS,
    "zh_HANT": ZH_HANT,
    "zh_CN": ZH_HANS,
}
