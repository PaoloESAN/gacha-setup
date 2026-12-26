import bpy

from bpy.props import EnumProperty
from bpy.types import Panel

from setup_wizard import bl_info
from setup_wizard.addon_updater import addon_updater_ops
from setup_wizard.domain.game_types import GameType
from setup_wizard.ui.addon_icon_manager import get_addon_icon_id


class CSW_PT_Updater_UI_Layout(Panel):
    bl_label = "Add-on info"
    bl_idname = 'CSW_PT_Updater_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        updater = addon_updater_ops.updater

        # Trigger background update check if interval reached
        addon_updater_ops.check_for_update_background()

        # Everything inside a single dark gray container box
        box = layout.box()

        # Top Header: Thumbnail + Title + Version
        header_row = box.row()

        # Thumbnail Image
        icon_id = get_addon_icon_id("addon_icon.png")
        icon_col = header_row.column()
        if icon_id:
            icon_col.template_icon(icon_value=icon_id, scale=3.2)
        else:
            icon_col.label(text="", icon="COMMUNITY")

        # Text Info
        text_col = header_row.column()

        raw_version = bl_info.get("version", (0, 0, 0))
        if len(raw_version) >= 4:
            ver_text = f"v{raw_version[0]}.{raw_version[1]}.{raw_version[2]} Beta {raw_version[3]}"
        else:
            ver_text = "v" + ".".join(str(v) for v in raw_version)

        text_col.separator(factor=0.75)

        # Line 1: Title + Website Link Icon
        row_title = text_col.row(align=True)
        row_title.label(text="Gacha Setup")
        web_btn = row_title.operator("wm.url_open", text="", icon="URL")
        web_btn.url = "https://gacha-setup.pages.dev/"

        text_col.separator(factor=0.3)

        # Line 2: Version + Changelog Link Icon (solo icono)
        row_ver = text_col.row(align=True)
        row_ver.label(text=ver_text)
        cl_btn = row_ver.operator("wm.url_open", text="", icon="TEXT")
        cl_btn.url = "https://github.com/PaoloESAN/gacha-setup/releases"

        # Need restart after update alert
        if not updater.auto_reload_post_update:
            saved_state = updater.json
            if saved_state and saved_state.get("just_updated", False):
                rst_col = box.column(align=True)
                rst_col.alert = True
                rst_col.operator(
                    "wm.quit_blender",
                    text="Restart Blender to Complete Update",
                    icon="ERROR"
                )
                return

        # New update ready alert
        if updater.update_ready:
            alert_col = box.column(align=True)
            alert_col.alert = True
            target_version = updater.update_version or "new version"
            alert_col.label(text=f"Update ready: {target_version}")
            alert_col.operator(
                addon_updater_ops.AddonUpdaterUpdateNow.bl_idname,
                text="Update Now",
                icon="IMPORT"
            )
            box.separator(factor=0.4)

        # Check for Updates Button
        if updater.async_checking:
            chk_row = box.row(align=True)
            chk_row.label(text="Checking for updates...")
            chk_row.operator(addon_updater_ops.AddonUpdaterEndBackground.bl_idname, text="", icon="X")
        elif updater.error is not None:
            err_col = box.column(align=True)
            err_col.label(text=str(updater.error))
            err_col.operator(addon_updater_ops.AddonUpdaterCheckNow.bl_idname, text="Retry Check", icon="FILE_REFRESH")
        else:
            box.operator(
                addon_updater_ops.AddonUpdaterCheckNow.bl_idname,
                text="Check for Updates",
                icon="FILE_REFRESH"
            )

        # Last check label (compact text)
        last_check = updater.json.get("last_check") if updater.json else None
        if last_check:
            date_only = last_check.split(" ")[0].split("T")[0]
            box.label(text=f"Last check: {date_only}")
        else:
            box.label(text="Last check: Never")

        # Checkboxes (Standard Blender Checkboxes)
        settings = addon_updater_ops.get_user_preferences(context)
        if settings:
            box.prop(settings, "auto_check_update", text="Auto-check for Updates")
            box.prop(settings, "include_beta_updates", text="Include Beta Versions")


class CSW_OT_SelectGame(bpy.types.Operator):
    bl_idname = "csw.select_game"
    bl_label = "Select Game"
    bl_description = "Select the game for the Character Setup Wizard"
    bl_options = {'INTERNAL'}

    game_type: bpy.props.StringProperty()

    def execute(self, context):
        context.scene.game_type_dropdown = self.game_type
        return {'FINISHED'}


class CSW_MT_GameSelectorMenu(bpy.types.Menu):
    bl_label = "Select Game"
    bl_idname = "CSW_MT_game_selector_menu"

    def draw(self, context):
        layout = self.layout
        current_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)

        row = layout.row()

        # Column 1: Hoyoverse
        col_hoyo = row.column()
        col_hoyo.label(text="Hoyoverse")
        col_hoyo.separator()
        hoyo_games = [
            (GameType.GENSHIN_IMPACT.name, "Genshin Impact"),
            (GameType.HONKAI_STAR_RAIL.name, "Honkai: Star Rail"),
            (GameType.ZENLESS_ZONE_ZERO.name, "Zenless Zone Zero"),
            (GameType.HONKAI_IMPACT_3RD.name, "Honkai Impact 3rd"),
            (GameType.HONKAI_NEXUS_ANIMA.name, "Honkai: Nexus Anima"),
            (GameType.MILASTRA_WONDERLAND.name, "Milastra Wonderland"),
        ]
        for g_type, g_label in hoyo_games:
            icon = "CHECKMARK" if current_game == g_type else "BLANK1"
            props = col_hoyo.operator("csw.select_game", text=g_label, icon=icon)
            props.game_type = g_type

        # Column 2: Others
        col_others = row.column()
        col_others.label(text="Others")
        col_others.separator()
        other_games = [
            (GameType.WUTHERING_WAVES.name, "Wuthering Waves"),
            (GameType.PUNISHING_GRAY_RAVEN.name, "Punishing Gray Raven"),
            (GameType.NEVERNESS_TO_EVERNESS.name, "Neverness to Everness"),
            (GameType.ARKNIGHTS_ENDFIELD.name, "Arknights: Endfield"),
            (GameType.SILVER_PALACE.name, "Silver Palace"),
        ]
        for g_type, g_label in other_games:
            icon = "CHECKMARK" if current_game == g_type else "BLANK1"
            props = col_others.operator("csw.select_game", text=g_label, icon=icon)
            props.game_type = g_type


class CSW_PT_Unified_Character_Setup_Wizard_UI_Layout(Panel):
    bl_label = "Character Setup Wizard"
    bl_idname = 'CSW_PT_Unified_Character_Setup_Wizard_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"

    bl_order = 1

    bpy.types.Scene.game_type_dropdown = EnumProperty(
        items=[
            (GameType.GENSHIN_IMPACT.name, 'Genshin Impact', 'Genshin Impact Setup'),
            (GameType.HONKAI_STAR_RAIL.name, 'Honkai: Star Rail', 'Honkai: Star Rail Setup'),
            (GameType.ZENLESS_ZONE_ZERO.name, 'Zenless Zone Zero', 'Zenless Zone Zero Setup'),
            (GameType.PUNISHING_GRAY_RAVEN.name, 'Punishing Gray Raven', 'Punishing Gray Raven Setup'),
            (GameType.HONKAI_IMPACT_3RD.name, 'Honkai Impact 3rd', 'Honkai Impact 3rd Setup'),
            (GameType.HONKAI_NEXUS_ANIMA.name, 'Honkai: Nexus Anima', 'Honkai: Nexus Anima Setup'),
            (GameType.MILASTRA_WONDERLAND.name, 'Milastra Wonderland', 'Milastra Wonderland Setup'),
            (GameType.NEVERNESS_TO_EVERNESS.name, 'Neverness to Everness', 'Neverness to Everness Setup'),
            (GameType.WUTHERING_WAVES.name, 'Wuthering Waves', 'Wuthering Waves Setup'),
            (GameType.ARKNIGHTS_ENDFIELD.name, 'Arknights: Endfield', 'Arknights: Endfield Setup'),
            (GameType.SILVER_PALACE.name, 'Silver Palace', 'Silver Palace Setup'),
        ],
        name='Game',
        description='Setup for the selected game',
        default=GameType.GENSHIN_IMPACT.name,
    )

    bpy.types.Scene.character_setup_wizard_logging_enabled = bpy.props.BoolProperty(
        name="(Debug) Enable Logging",
        description="Enables Logging to Addon Config Directory for Character Setup Wizard",
        default=False
    )

    def draw(self, context):
        layout = self.layout
        main_box = layout.box()

        game_display_names = {
            GameType.GENSHIN_IMPACT.name: "Genshin Impact",
            GameType.HONKAI_STAR_RAIL.name: "Honkai: Star Rail",
            GameType.ZENLESS_ZONE_ZERO.name: "Zenless Zone Zero",
            GameType.PUNISHING_GRAY_RAVEN.name: "Punishing Gray Raven",
            GameType.HONKAI_IMPACT_3RD.name: "Honkai Impact 3rd",
            GameType.HONKAI_NEXUS_ANIMA.name: "Honkai: Nexus Anima",
            GameType.MILASTRA_WONDERLAND.name: "Milastra Wonderland",
            GameType.NEVERNESS_TO_EVERNESS.name: "Neverness to Everness",
            GameType.WUTHERING_WAVES.name: "Wuthering Waves",
            GameType.ARKNIGHTS_ENDFIELD.name: "Arknights: Endfield",
            GameType.SILVER_PALACE.name: "Silver Palace",
        }
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        curr_label = game_display_names.get(selected_game, "Genshin Impact")

        selector_row = main_box.row(align=True)
        selector_row.menu("CSW_MT_game_selector_menu", text=f"Game:  {curr_label}")

        game_op_map = {
            GameType.GENSHIN_IMPACT.name: ('genshin.setup_wizard_ui', GameType.GENSHIN_IMPACT.name, 'EXEC_DEFAULT'),
            GameType.HONKAI_STAR_RAIL.name: ('honkai_star_rail.setup_wizard_ui', GameType.HONKAI_STAR_RAIL.name, 'EXEC_DEFAULT'),
            GameType.PUNISHING_GRAY_RAVEN.name: ('punishing_gray_raven.setup_wizard_ui', GameType.PUNISHING_GRAY_RAVEN.name, 'EXEC_DEFAULT'),
            GameType.HONKAI_IMPACT_3RD.name: ('honkai_impact_3rd.setup_wizard_ui', GameType.HONKAI_IMPACT_3RD.name, 'EXEC_DEFAULT'),
            GameType.HONKAI_NEXUS_ANIMA.name: ('honkai_nexus_anima.setup_wizard_ui', GameType.HONKAI_NEXUS_ANIMA.name, 'EXEC_DEFAULT'),
            GameType.MILASTRA_WONDERLAND.name: ('milastra_wonderland.setup_wizard_ui', GameType.MILASTRA_WONDERLAND.name, 'INVOKE_DEFAULT'),
            GameType.ZENLESS_ZONE_ZERO.name: ('zenless_zone_zero.setup_wizard_ui', GameType.ZENLESS_ZONE_ZERO.name, 'EXEC_DEFAULT'),
            GameType.NEVERNESS_TO_EVERNESS.name: ('neverness_to_everness.setup_wizard_ui', GameType.NEVERNESS_TO_EVERNESS.name, 'INVOKE_DEFAULT'),
            GameType.WUTHERING_WAVES.name: ('wuthering_waves.setup_wizard_ui', GameType.WUTHERING_WAVES.name, 'INVOKE_DEFAULT'),
            GameType.ARKNIGHTS_ENDFIELD.name: ('arknights_endfield.setup_wizard_ui', GameType.ARKNIGHTS_ENDFIELD.name, 'INVOKE_DEFAULT'),
            GameType.SILVER_PALACE.name: ('silver_palace.setup_wizard_ui', GameType.SILVER_PALACE.name, 'INVOKE_DEFAULT'),
        }

        info = game_op_map.get(selected_game)
        if not info:
            return

        op_name, gt_name, op_context = info

        run_entire_setup_column = main_box.column()

        from setup_wizard.ui.gi_ui_setup_wizard_menu import OperatorFactory
        OperatorFactory.create(
            run_entire_setup_column,
            op_name,
            'Setup Character',
            'PLAY',
            operator_context=op_context,
            game_type=gt_name,
        )

        select_column = main_box.column()
        select_column.operator_context = 'INVOKE_DEFAULT'
        select_column.operator('gacha.select_character', text='Select Character', icon='OUTLINER_OB_ARMATURE')

        from setup_wizard.utils.better_fbx_utils import should_show_better_fbx_warning
        if should_show_better_fbx_warning(selected_game):
            warn_col = run_entire_setup_column.column()
            warn_col.alert = True
            warn_col.label(text="FBX import requires BetterFBX add-on", icon="ERROR")

        from setup_wizard.services.isolation import isolation_service
        isolation_service.draw_setup_status_box(main_box, context, run_entire_setup_column)


STATIC_SHADER_CREDITS = {
    GameType.HONKAI_STAR_RAIL.name: "Shader made by Festivity",
    GameType.WUTHERING_WAVES.name: "Shader made by nytsjared",
    GameType.ARKNIGHTS_ENDFIELD.name: "Shader made by Xiyang",
    GameType.PUNISHING_GRAY_RAVEN.name: "Shader made by nytsjared",
    GameType.HONKAI_IMPACT_3RD.name: "Shader made by max",
    GameType.HONKAI_NEXUS_ANIMA.name: "Shader made by stalomeow",
}


def draw_shader_credit_row(layout, text, alignment='RIGHT'):
    row_by = layout.row(align=True)
    row_by.alignment = alignment
    row_by.label(text=text)


def draw_file_browser_setup_settings(layout, context, game_type=None, operator=None):
    """Draw unified Setup Settings inside the file browser operator panel."""
    selected_game = game_type or getattr(context.scene, "game_type_dropdown", GameType.GENSHIN_IMPACT.name)

    settings_box = layout.box()
    settings_header = settings_box.row()
    settings_header.label(text="Setup Settings", icon="PREFERENCES")

    settings_col = settings_box.column()
    props = getattr(context.scene, "character_rigger_props", None)

    # 1. Shader settings & credits
    has_shader = False
    if selected_game in (GameType.GENSHIN_IMPACT.name, GameType.MILASTRA_WONDERLAND.name):
        from setup_wizard.ui.gi_ui_setup_wizard_menu import draw_gi_shader_choice
        has_shader = draw_gi_shader_choice(settings_col, context.scene)
    elif selected_game == GameType.ZENLESS_ZONE_ZERO.name:
        if bpy.app.version >= (5, 2, 0) and hasattr(context.scene, "zzz_shader_type"):
            settings_col.prop(context.scene, "zzz_shader_type", text="Shader")
            if getattr(context.scene, "zzz_shader_type", "LEGACY") == "KYTHERA":
                draw_shader_credit_row(settings_col, "Made by Kythera", alignment='RIGHT')
            else:
                draw_shader_credit_row(settings_col, "Made by BonnyAnimations, Aiko, Just Scaasi", alignment='RIGHT')
        else:
            draw_shader_credit_row(settings_col, "Shader made by BonnyAnimations, Aiko, Just Scaasi", alignment='LEFT')
        has_shader = True
    elif selected_game == GameType.SILVER_PALACE.name:
        from setup_wizard.ui.sp_character_settings import draw_sp_shader_choice
        has_shader = draw_sp_shader_choice(settings_col, context.scene)
        if not has_shader:
            draw_shader_credit_row(settings_col, "Shader made by Zutomi, Gladius Tyrfing", alignment='LEFT')
            has_shader = True
    elif selected_game in STATIC_SHADER_CREDITS:
        draw_shader_credit_row(settings_col, STATIC_SHADER_CREDITS[selected_game], alignment='LEFT')
        has_shader = True
    if has_shader:
        settings_col.separator(factor=0.6)

    # 3. Disable Rigging
    if props:
        rig_box = settings_col.box()
        rig_col = rig_box.column(align=False)
        rig_col.prop(props, "disable_rigging", text="Disable Rigging")
        rig_col.separator(factor=0.3)
        rig_info_col = rig_col.column(align=True)
        rig_info_col.scale_y = 0.8
        rig_info_col.label(text="Enable for props, weapons,", icon="INFO")
        rig_info_col.label(text="objects, or animations only.")
        settings_col.separator(factor=0.6)

    # 4. Physics
    if props:
        enable_physics = getattr(props, "enable_hair_clothes_physics", getattr(props, "enable_hair_dress_physics", False))
        settings_col.prop(props, "enable_hair_clothes_physics", text="Hair & Clothes Physics")
        if enable_physics:
            sliders_col = settings_col.column()
            sliders_col.prop(props, "hair_physics_influence", text="Hair", slider=True)
            sliders_col.prop(props, "clothes_physics_influence", text="Clothes", slider=True)
            info_box = sliders_col.box()
            info_col = info_box.column(align=True)
            info_col.scale_y = 0.8
            info_col.label(text="You can adjust these values later", icon="INFO")
            info_col.label(text="in the Items section under")
            info_col.label(text="Character Settings.")


class CSW_PT_Old_Setup_UI_Layout(Panel):
    bl_label = "Old Setup"
    bl_idname = 'CSW_PT_Old_Setup_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_order = 3
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        pass

