import os

try:
    import bpy
    from bpy.app.handlers import persistent
    from bpy.types import Operator
except ImportError:
    bpy = None

if bpy is not None:
    from setup_wizard.services.isolation import isolation_service

    @persistent
    def _clear_stale_setup_state(_dummy=None):
        """Reset persisted setup-running flags when opening a .blend with no live worker."""
        if isolation_service.job_is_running():
            return
        for scene in getattr(bpy.data, "scenes", ()):
            if getattr(scene, "gacha_setup_is_running", False):
                scene.gacha_setup_is_running = False
                status = getattr(scene, "gacha_setup_status", "")
                if status and "error" not in status.lower() and "failed" not in status.lower():
                    scene.gacha_setup_status = "Idle"

    class GACHA_OT_CancelIsolatedSetup(Operator):
        """Cancels the character setup running in the background"""

        bl_idname = "hoyoverse.cancel_isolated_setup"
        bl_label = "Cancel Setup"

        def execute(self, context):
            if isolation_service.cancel_job():
                self.report({"INFO"}, "Setup process cancelled.")
                return {"FINISHED"}
            self.report({"WARNING"}, "No active setup process.")
            return {"CANCELLED"}

    class GACHA_OT_OpenIsolatedSetupLog(Operator):
        """Open the last setup log in a Text Editor (existing area or a new Blender window)"""

        bl_idname = "hoyoverse.open_isolated_setup_log"
        bl_label = "Open Setup Log"

        def execute(self, context):
            from setup_wizard.services.isolation.isolation_service import (
                SETUP_LOG_TEXT_NAME,
                store_setup_log_text,
            )

            text = bpy.data.texts.get(SETUP_LOG_TEXT_NAME)
            if text is None:
                log_path = getattr(context.scene, "gacha_setup_last_log", "")
                if log_path and os.path.isfile(log_path):
                    text = store_setup_log_text(log_path)
            if text is None:
                self.report({"INFO"}, "No setup log available yet.")
                return {"CANCELLED"}

            screen = getattr(context, "screen", None)
            area = (
                next((a for a in screen.areas if a.type == "TEXT_EDITOR"), None)
                if screen is not None
                else None
            )
            if area is None:
                wm = getattr(context, "window_manager", None)
                if wm is None or bpy.app.background:
                    self.report({"INFO"}, f"Log is available in Text Editor as '{text.name}'.")
                    return {"FINISHED"}
                windows = set(wm.windows)
                bpy.ops.wm.window_new()
                window = next((w for w in wm.windows if w not in windows), None)
                if window is None:
                    self.report({"INFO"}, f"Log is available in Text Editor as '{text.name}'.")
                    return {"FINISHED"}
                area = window.screen.areas[0]
                area.type = "TEXT_EDITOR"
            space = area.spaces.active
            space.text = text
            space.top = 0
            space.show_word_wrap = True
            return {"FINISHED"}

    CLASSES = (
        GACHA_OT_CancelIsolatedSetup,
        GACHA_OT_OpenIsolatedSetupLog,
    )

    def register():
        for cls in CLASSES:
            bpy.utils.register_class(cls)

        bpy.types.Scene.gacha_setup_is_running = bpy.props.BoolProperty(
            name="Gacha Setup Running",
            default=False,
        )
        bpy.types.Scene.gacha_setup_status = bpy.props.StringProperty(
            name="Gacha Setup Status",
            default="Idle",
        )
        bpy.types.Scene.gacha_setup_last_log = bpy.props.StringProperty(
            name="Gacha Setup Last Log",
            default="",
            subtype="FILE_PATH",
        )

        if _clear_stale_setup_state not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_clear_stale_setup_state)

    def unregister():
        if _clear_stale_setup_state in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_clear_stale_setup_state)

        isolation_service.cancel_job()

        for name in (
            "gacha_setup_is_running",
            "gacha_setup_status",
            "gacha_setup_last_log",
        ):
            if hasattr(bpy.types.Scene, name):
                delattr(bpy.types.Scene, name)

        for cls in reversed(CLASSES):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
