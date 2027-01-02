import bpy

from bpy.props import EnumProperty
from bpy.types import Panel

from setup_wizard import ADDON_INFO
from setup_wizard.addon_updater import addon_updater_ops
from setup_wizard.domain.game_types import GameType
from setup_wizard.ui.addon_icon_manager import get_addon_icon_id


class CSW_PT_Updates_Popover(Panel):
    bl_label = "Update Options"
    bl_idname = "CSW_PT_Updates_Popover"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_ui_units_x = 11

    def draw(self, context):
        layout = self.layout
        updater = addon_updater_ops.updater

        if updater.error is not None:
            layout.label(text=str(updater.error), icon="ERROR")
            layout.separator(factor=0.3)

        # Last check label
        last_check = updater.json.get("last_check") if updater.json else None
        if last_check:
            date_only = last_check.split(" ")[0].split("T")[0]
            layout.label(text=f"Last check: {date_only}")
        else:
            layout.label(text="Last check: Never")

        # Update options checkboxes
        settings = addon_updater_ops.get_user_preferences(context)
        if settings:
            layout.separator(factor=0.3)
            layout.prop(settings, "auto_check_update", text="Auto-check for Updates")
            layout.prop(settings, "include_beta_updates", text="Include Beta Versions")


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

        # Thumbnail Image (uses game's optional change_logo if set, else default logo)
        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.ui.addon_icon_manager import resolve_addon_logo_icon_id

        _sel_game = getattr(context.scene, "game_type_dropdown", "")
        _gdef = get_registry_hub().games.get(_sel_game)
        icon_id = resolve_addon_logo_icon_id(_gdef, "addon_icon.png")
        icon_col = header_row.column()
        if icon_id:
            icon_col.template_icon(icon_value=icon_id, scale=3.2)
        else:
            icon_col.label(text="", icon="COMMUNITY")

        # Text Info
        text_col = header_row.column()

        raw_version = ADDON_INFO.get("version", (0, 0, 0))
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

        # Global Settings button directly underneath the addon logo
        box.operator("gacha.open_global_settings", text="Settings", icon="PREFERENCES")

        # Surface critical update alerts inline
        if not updater.auto_reload_post_update:
            saved_state = updater.json
            if saved_state and saved_state.get("just_updated", False):
                rst_col = box.column(align=True)
                rst_col.alert = True
                rst_col.operator(
                    "wm.quit_blender",
                    text="Restart Blender to Complete Update",
                    icon="ERROR",
                )
                return

        if updater.update_ready:
            alert_col = box.column(align=True)
            alert_col.alert = True
            target_version = updater.update_version or "new version"
            alert_col.operator(
                addon_updater_ops.AddonUpdaterUpdateNow.bl_idname,
                text=f"Update Ready: {target_version}",
                icon="IMPORT",
            )

        # Split row: Check for Updates button + compact popover chevron for options
        upd_row = box.row(align=True)
        btn_row = upd_row.row(align=True)
        if updater.async_checking:
            btn_row.label(text="Checking for updates...")
            btn_row.operator(addon_updater_ops.AddonUpdaterEndBackground.bl_idname, text="", icon="X")
        elif updater.error is not None:
            btn_row.operator(
                addon_updater_ops.AddonUpdaterCheckNow.bl_idname,
                text="Retry Check",
                icon="FILE_REFRESH",
            )
        else:
            btn_row.operator(
                addon_updater_ops.AddonUpdaterCheckNow.bl_idname,
                text="Check for Updates",
                icon="FILE_REFRESH",
            )
        pop_btn = upd_row.operator("wm.call_panel", text="", icon="DOWNARROW_HLT")
        pop_btn.name = "CSW_PT_Updates_Popover"
        pop_btn.keep_open = True


class CSW_OT_SelectGame(bpy.types.Operator):
    bl_idname = "csw.select_game"
    bl_label = "Select Game"
    bl_description = "Select the game for the Character Setup Wizard"
    bl_options = {'INTERNAL'}

    game_type: bpy.props.StringProperty()

    def execute(self, context):
        context.scene.game_type_dropdown = self.game_type
        context.scene["_gacha_user_selected_game"] = True
        return {'FINISHED'}


class CSW_MT_GameSelectorMenu(bpy.types.Menu):
    bl_label = "Select Game"
    bl_idname = "CSW_MT_game_selector_menu"

    def draw(self, context):
        layout = self.layout
        current_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)

        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.core.user_store import UserConfigStore
        hub = get_registry_hub()
        prefs = UserConfigStore().load_general_prefs()
        hidden_games = set(prefs.hidden_games or ())
        visible_games = [g for g in hub.games.values() if g.id not in hidden_games]
        if not visible_games:
            visible_games = [g for g in hub.games.values() if g.id == current_game] or list(hub.games.values())
        grouped = {}
        for gdef in visible_games:
            grouped.setdefault((gdef.category or "").strip() or "Others", []).append((gdef.id, gdef.display_name, gdef))

        if not grouped:
            grouped["Hoyoverse"] = [
                (GameType.GENSHIN_IMPACT.name, "Genshin Impact", None),
                (GameType.HONKAI_STAR_RAIL.name, "Honkai: Star Rail", None),
                (GameType.ZENLESS_ZONE_ZERO.name, "Zenless Zone Zero", None),
                (GameType.HONKAI_IMPACT_3RD.name, "Honkai Impact 3rd", None),
                (GameType.HONKAI_NEXUS_ANIMA.name, "Honkai: Nexus Anima", None),
                (GameType.MILASTRA_WONDERLAND.name, "Milastra Wonderland", None),
            ]
            grouped["Others"] = [
                (GameType.WUTHERING_WAVES.name, "Wuthering Waves", None),
                (GameType.PUNISHING_GRAY_RAVEN.name, "Punishing Gray Raven", None),
                (GameType.NEVERNESS_TO_EVERNESS.name, "Neverness to Everness", None),
                (GameType.ARKNIGHTS_ENDFIELD.name, "Arknights: Endfield", None),
                (GameType.SILVER_PALACE.name, "Silver Palace", None),
            ]

        from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs

        row = layout.row()
        ordered_cats = [c for c in ("Hoyoverse", "Others") if c in grouped] + sorted(
            c for c in grouped if c not in ("Hoyoverse", "Others")
        )
        for cat in ordered_cats:
            col = row.column()
            col.label(text=cat)
            col.separator()
            for g_type, g_label, gdef_item in grouped[cat]:
                default_icon = "CHECKMARK" if current_game == g_type else "BLANK1"
                icon_kw = resolve_game_icon_kwargs(gdef_item, default_icon=default_icon)
                props = col.operator("csw.select_game", text=g_label, **icon_kw)
                props.game_type = g_type


_GAME_ENUM_CACHE = []


def _dynamic_game_items(self, context):
    global _GAME_ENUM_CACHE
    from setup_wizard.api.registries import get_registry_hub
    hub = get_registry_hub()
    items = [
        (gdef.id, gdef.display_name, f"{gdef.display_name} Setup")
        for gdef in hub.games.values()
    ]
    if not items:
        items = [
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
        ]
    _GAME_ENUM_CACHE = items
    return _GAME_ENUM_CACHE


_EXT_SHADER_ITEMS_CACHE = []


def _sync_ext_shader_for_game(scene, game_id: str) -> None:
    """Sync ``scene.gacha_ext_shader_override`` to the user's configured default shader for ``game_id``."""
    if scene is None or not hasattr(scene, "gacha_ext_shader_override"):
        return
    try:
        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.api.helpers import MaterialsAPI
        from setup_wizard.core.user_store import UserConfigStore
        hub = get_registry_hub()
        pref_id = UserConfigStore().get_preferred_shader(game_id, include_universal=False) or ""
        pref_sdef = hub.shaders.get(pref_id) if pref_id else None
        if (
            pref_sdef is not None
            and not pref_sdef.builtin
            and getattr(pref_sdef, "user_selectable", True)
            and pref_sdef.applies_to_game(game_id)
            and pref_sdef.is_compatible_with_blender()
        ):
            target = pref_id
        else:
            ext_def = MaterialsAPI.get_preferred_extension_default_shader(game_id, hub=hub)
            target = ext_def.id if ext_def is not None else "BUILTIN"
        scene.gacha_ext_shader_override = target
    except Exception:
        try:
            scene.gacha_ext_shader_override = "BUILTIN"
        except Exception:
            pass


def _on_game_type_dropdown_update(self, context):
    _sync_ext_shader_for_game(self, getattr(self, "game_type_dropdown", ""))


def _dynamic_ext_shader_items(self, context):
    """Normalized shader dropdown for any game with extension-provided alternative shaders.

    Always shows the game's real built-in shader name (id='BUILTIN') alongside each compatible
    user-selectable extension/multishader with zero duplicates. If an extension shader sets
    ``prefer_as_default=True``, the last-registered compatible one is placed first.
    """
    global _EXT_SHADER_ITEMS_CACHE
    items = []
    try:
        selected_game = getattr(self, "game_type_dropdown", GameType.GENSHIN_IMPACT.name)
        from setup_wizard.api.registries import get_registry_hub
        from setup_wizard.api.helpers import MaterialsAPI
        hub = get_registry_hub()
        gdef = hub.games.get(selected_game)
        builtin_label = "Default Shader"
        if gdef is not None and gdef.default_shader_id:
            def_s = hub.shaders.get(gdef.default_shader_id)
            if def_s is not None and def_s.display_name:
                builtin_label = def_s.display_name
        builtin_item = ("BUILTIN", builtin_label, f"Use {gdef.display_name if gdef else selected_game}'s built-in shader")
        ext_items = []
        pref_sdef = MaterialsAPI.get_preferred_extension_default_shader(selected_game, hub=hub)
        preferred_id = pref_sdef.id if pref_sdef is not None else None
        for sdef in hub.shaders_for_game(selected_game):
            if sdef.builtin or not getattr(sdef, "user_selectable", True):
                continue
            if not sdef.is_compatible_with_blender():
                continue
            author = str((sdef.metadata or {}).get("author") or "").strip()
            desc = f"{sdef.display_name} by {author}" if author else sdef.display_name
            ext_items.append((sdef.id, sdef.display_name, desc))
        if preferred_id:
            first = [it for it in ext_items if it[0] == preferred_id]
            rest = [it for it in ext_items if it[0] != preferred_id]
            items = first + [builtin_item] + rest
        else:
            items = [builtin_item] + ext_items
    except Exception:
        items = [("BUILTIN", "Default Shader", "Use the built-in shader for this game")]
    _EXT_SHADER_ITEMS_CACHE = items
    return items


class CSW_PT_Unified_Character_Setup_Wizard_UI_Layout(Panel):
    bl_label = "Character Setup Wizard"
    bl_idname = 'CSW_PT_Unified_Character_Setup_Wizard_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"

    bl_order = 1

    bpy.types.Scene.game_type_dropdown = EnumProperty(
        items=_dynamic_game_items,
        name='Game',
        description='Setup for the selected game',
        update=_on_game_type_dropdown_update,
    )

    bpy.types.Scene.gacha_ext_shader_override = EnumProperty(
        items=_dynamic_ext_shader_items,
        name='Shader',
        description='Alternative shader registered by an extension for the selected game',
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
        from setup_wizard.api.registries import get_registry_hub
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        gdef = get_registry_hub().games.get(selected_game)
        curr_label = gdef.display_name if gdef else game_display_names.get(selected_game, selected_game)

        from setup_wizard.ui.addon_icon_manager import resolve_game_icon_kwargs

        selector_row = main_box.row(align=True)
        icon_kw = resolve_game_icon_kwargs(gdef, default_icon="NONE")
        selector_row.menu("CSW_MT_game_selector_menu", text=f"Game:  {curr_label}", **icon_kw)

        draw_extension_ui_slots(
            main_box,
            context,
            "below_game_selector",
            game_id=selected_game,
        )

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
        if not info and gdef and gdef.wizard_operator:
            info = (gdef.wizard_operator, gdef.id, 'INVOKE_DEFAULT')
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
        has_zzz_ext = False
        try:
            from setup_wizard.api.registries import get_registry_hub
            has_zzz_ext = any(not s.builtin and getattr(s, "user_selectable", True) for s in get_registry_hub().shaders_for_game(selected_game))
        except Exception:
            pass
        if (bpy.app.version >= (5, 2, 0) or has_zzz_ext) and hasattr(context.scene, "zzz_shader_type"):
            settings_col.prop(context.scene, "zzz_shader_type", text="Shader")
            zzz_sel = getattr(context.scene, "zzz_shader_type", "LEGACY")
            if zzz_sel == "KYTHERA":
                draw_shader_credit_row(settings_col, "Made by Kythera", alignment='RIGHT')
            elif zzz_sel == "LEGACY":
                draw_shader_credit_row(settings_col, "Made by BonnyAnimations, Aiko, Just Scaasi", alignment='RIGHT')
            else:
                try:
                    from setup_wizard.api.registries import get_registry_hub
                    sdef = get_registry_hub().shaders.get(zzz_sel)
                    if sdef is not None:
                        author = str((sdef.metadata or {}).get("author") or "").strip()
                        draw_shader_credit_row(
                            settings_col,
                            f"Made by {author}" if author else sdef.display_name,
                            alignment='RIGHT',
                        )
                except Exception:
                    pass
        else:
            draw_shader_credit_row(settings_col, "Shader made by BonnyAnimations, Aiko, Just Scaasi", alignment='LEFT')
        has_shader = True
    elif selected_game == GameType.SILVER_PALACE.name:
        from setup_wizard.ui.sp_character_settings import draw_sp_shader_choice
        has_shader = draw_sp_shader_choice(settings_col, context.scene)
        if not has_shader:
            draw_shader_credit_row(settings_col, "Shader made by Zutomi, Gladius Tyrfing", alignment='LEFT')
            has_shader = True
    else:
        ext_shaders = []
        try:
            from setup_wizard.api.registries import get_registry_hub
            ext_shaders = [
                s for s in get_registry_hub().shaders_for_game(selected_game)
                if not s.builtin and getattr(s, "user_selectable", True) and s.is_compatible_with_blender()
            ]
        except Exception:
            pass
        if ext_shaders and hasattr(context.scene, "gacha_ext_shader_override"):
            settings_col.prop(context.scene, "gacha_ext_shader_override", text="Shader")
            ov = getattr(context.scene, "gacha_ext_shader_override", "DEFAULT")
            eff_id = None
            try:
                from setup_wizard import api as sw_api
                eff_id = sw_api.materials.resolve_effective_extension_shader_id(selected_game, ov)
            except Exception:
                eff_id = None if ov in ("", "DEFAULT", "BUILTIN") else ov
            if eff_id:
                try:
                    from setup_wizard.api.registries import get_registry_hub
                    sdef = get_registry_hub().shaders.get(eff_id)
                    if sdef is not None:
                        author = str((sdef.metadata or {}).get("author") or "").strip()
                        draw_shader_credit_row(
                            settings_col,
                            f"Made by {author}" if author else sdef.display_name,
                            alignment='RIGHT',
                        )
                except Exception:
                    pass
            elif selected_game in STATIC_SHADER_CREDITS:
                draw_shader_credit_row(settings_col, STATIC_SHADER_CREDITS[selected_game], alignment='RIGHT')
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

    draw_extension_ui_slots(
        settings_col,
        context,
        "setup_settings",
        game_id=selected_game,
        operator=operator,
    )


def draw_extension_ui_slots(layout, context, placement, game_id="", operator=None):
    """Draw registered extension ``UISlotSpec`` callbacks for ``placement`` and ``game_id``."""
    import inspect
    from setup_wizard.api.registries import get_registry_hub

    slots = get_registry_hub().ui_slots_for(placement, game_id)
    for spec in slots:
        cb = spec.draw_callback
        if not callable(cb):
            continue
        try:
            target = layout.box() if spec.use_box else layout
            if spec.use_box and spec.display_name:
                target.label(text=spec.display_name, icon=spec.icon or "NONE")
            sig = inspect.signature(cb)
            params = list(sig.parameters.values())
            accepts_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
            pos_count = sum(
                1
                for p in params
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            )
            if accepts_varargs or pos_count >= 4:
                cb(target, context, game_id, operator)
            elif pos_count == 3:
                cb(target, context, game_id)
            else:
                cb(target, context)
        except Exception as exc:
            print(f"[GACHA SETUP] UI slot '{spec.id}' ({placement}) draw error: {exc}")


_RIG_STEP = "__RIG_CHARACTER__"


def _step(operator, text, icon, operator_context='EXEC_DEFAULT', **kwargs):
    return {
        "operator": operator,
        "text": text,
        "icon": icon,
        "operator_context": operator_context,
        "kwargs": kwargs,
    }


def _manual_basic_steps_map():
    return {
        GameType.GENSHIN_IMPACT.name: [
            _step('genshin.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.GENSHIN_IMPACT.name),
            _step('genshin.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.GENSHIN_IMPACT.name),
            _step('genshin.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.GENSHIN_IMPACT.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('genshin.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.GENSHIN_IMPACT.name),
        ],
        GameType.MILASTRA_WONDERLAND.name: [
            _step('genshin.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.MILASTRA_WONDERLAND.name),
            _step('genshin.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.MILASTRA_WONDERLAND.name),
            _step('genshin.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.MILASTRA_WONDERLAND.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('genshin.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.MILASTRA_WONDERLAND.name),
        ],
        GameType.HONKAI_STAR_RAIL.name: [
            _step('honkai_star_rail.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.HONKAI_STAR_RAIL.name),
            _step('honkai_star_rail.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.HONKAI_STAR_RAIL.name),
            _step('honkai_star_rail.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.HONKAI_STAR_RAIL.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('honkai_star_rail.create_shapekey_panel', 'Create Shapekey Panel', 'FACE_MAPS'),
            _step('honkai_star_rail.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.HONKAI_STAR_RAIL.name),
        ],
        GameType.ZENLESS_ZONE_ZERO.name: [
            _step('zenless_zone_zero.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.ZENLESS_ZONE_ZERO.name),
            _step('zenless_zone_zero.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.ZENLESS_ZONE_ZERO.name),
            _step('zenless_zone_zero.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.ZENLESS_ZONE_ZERO.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('zenless_zone_zero.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.ZENLESS_ZONE_ZERO.name),
        ],
        GameType.WUTHERING_WAVES.name: [
            _step('wuthering_waves.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', 'INVOKE_DEFAULT', game_type=GameType.WUTHERING_WAVES.name),
            _step('wuthering_waves.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.WUTHERING_WAVES.name),
            _step('wuthering_waves.set_up_outlines', 'Set Up Outlines', 'MOD_SOLIDIFY', game_type=GameType.WUTHERING_WAVES.name),
            _RIG_STEP,
            _step('wuthering_waves.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.WUTHERING_WAVES.name),
        ],
        GameType.NEVERNESS_TO_EVERNESS.name: [
            _step('neverness_to_everness.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', 'INVOKE_DEFAULT', game_type=GameType.NEVERNESS_TO_EVERNESS.name),
            _step('neverness_to_everness.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.NEVERNESS_TO_EVERNESS.name),
            _step('neverness_to_everness.set_up_outlines', 'Set Up Outlines', 'MOD_SOLIDIFY', game_type=GameType.NEVERNESS_TO_EVERNESS.name),
            _RIG_STEP,
            _step('neverness_to_everness.create_shapekey_panel', 'Create Shapekey Panel', 'FACE_MAPS'),
            _step('neverness_to_everness.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.NEVERNESS_TO_EVERNESS.name),
        ],
        GameType.ARKNIGHTS_ENDFIELD.name: [
            _step('arknights_endfield.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', 'INVOKE_DEFAULT', game_type=GameType.ARKNIGHTS_ENDFIELD.name),
            _step('arknights_endfield.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.ARKNIGHTS_ENDFIELD.name),
            _step('arknights_endfield.set_up_outlines', 'Set Up Outlines', 'MOD_SOLIDIFY', game_type=GameType.ARKNIGHTS_ENDFIELD.name),
            _RIG_STEP,
            _step('arknights_endfield.create_shapekey_panel', 'Create Shapekey Panel', 'FACE_MAPS'),
            _step('arknights_endfield.setup_compositor_nodes', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
            _step('arknights_endfield.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.ARKNIGHTS_ENDFIELD.name),
        ],
        GameType.PUNISHING_GRAY_RAVEN.name: [
            _step('punishing_gray_raven.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.PUNISHING_GRAY_RAVEN.name),
            _step('punishing_gray_raven.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.PUNISHING_GRAY_RAVEN.name),
            _step('punishing_gray_raven.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.PUNISHING_GRAY_RAVEN.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('punishing_gray_raven.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.PUNISHING_GRAY_RAVEN.name),
            _step('punishing_gray_raven.set_up_chibi_face_mesh', 'Set Up Chibi Face Mesh', 'MESH_UVSPHERE'),
            _step('punishing_gray_raven.import_chibi_face_texture', 'Import Chibi Face Texture', 'TEXTURE', 'INVOKE_DEFAULT'),
            _step('punishing_gray_raven.paint_vertex_colors', 'Paint Vertex Colors', 'VPAINT_HLT'),
            _step('punishing_gray_raven.paint_face_shadow_texture', 'Paint Face Shadow Texture', 'BRUSH_DATA'),
            _step('punishing_gray_raven.paint_vertex_erase_face_alpha', 'Erase Face Alpha', 'TRASH'),
        ],
        GameType.HONKAI_IMPACT_3RD.name: [
            _step('honkai_impact_3rd.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.HONKAI_IMPACT_3RD.name),
            _step('honkai_impact_3rd.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.HONKAI_IMPACT_3RD.name),
            _step('honkai_impact_3rd.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.HONKAI_IMPACT_3RD.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('honkai_impact_3rd.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.HONKAI_IMPACT_3RD.name),
        ],
        GameType.HONKAI_NEXUS_ANIMA.name: [
            _step('honkai_nexus_anima.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', game_type=GameType.HONKAI_NEXUS_ANIMA.name),
            _step('honkai_nexus_anima.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.HONKAI_NEXUS_ANIMA.name),
            _step('honkai_nexus_anima.set_up_outlines', 'Set Up Outlines', 'GEOMETRY_NODES', game_type=GameType.HONKAI_NEXUS_ANIMA.name),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
            _RIG_STEP,
            _step('honkai_nexus_anima.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.HONKAI_NEXUS_ANIMA.name),
        ],
        GameType.SILVER_PALACE.name: [
            _step('silver_palace.set_up_character', 'Set Up Character', 'OUTLINER_OB_ARMATURE', 'INVOKE_DEFAULT', game_type=GameType.SILVER_PALACE.name),
            _step('silver_palace.set_up_materials', 'Set Up Materials', 'MATERIAL', game_type=GameType.SILVER_PALACE.name),
            _step('silver_palace.set_up_outlines', 'Set Up Outlines', 'MOD_SOLIDIFY', game_type=GameType.SILVER_PALACE.name),
            _RIG_STEP,
            _step('silver_palace.create_shapekey_panel', 'Create Shapekey Panel', 'FACE_MAPS'),
            _step('silver_palace.finish_setup', 'Finish Setup', 'CHECKMARK', game_type=GameType.SILVER_PALACE.name),
        ],
    }


def _manual_advanced_groups(game_id: str):
    groups = [
        ("Model & Cleanup", [
            _step('genshin.import_model', 'Import Character Model', 'OUTLINER_OB_ARMATURE', 'INVOKE_DEFAULT', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.delete_empties', 'Delete Empties', 'TRASH', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.clear_pose', 'Clear Pose', 'ARMATURE_DATA', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.reorient_bones', 'Reorient Bones', 'BONE_DATA', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.fix_transformations', 'Fix Transformations', 'CON_LOCLIKE'),
        ]),
        ("Materials", [
            _step('genshin.import_materials', 'Import Materials', 'IMPORT', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.replace_default_materials', 'Replace Default Materials', 'MATERIAL', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.import_textures', 'Import Character Textures', 'TEXTURE', 'INVOKE_DEFAULT', game_type=game_id, setup_mode='ADVANCED'),
            _step('genshin.import_material_data', 'Import Material Data', 'FILE_TEXT', game_type=game_id, setup_mode='ADVANCED'),
        ]),
    ]

    outline_steps = [
        _step('genshin.import_outlines', 'Import Outlines', 'IMPORT', game_type=game_id, setup_mode='ADVANCED'),
        _step('genshin.setup_geometry_nodes', 'Setup Geometry Nodes', 'GEOMETRY_NODES', game_type=game_id, setup_mode='ADVANCED'),
        _step('genshin.import_outline_lightmaps', 'Import Outline Lightmaps', 'IMAGE_DATA', 'INVOKE_DEFAULT', game_type=game_id, setup_mode='ADVANCED'),
    ]
    if game_id == GameType.ZENLESS_ZONE_ZERO.name:
        outline_steps.append(_step('zenless_zone_zero.create_face_outline_mask', 'Create Face Outline Mask', 'IMAGE_DATA'))
    groups.append(("Outlines", outline_steps))

    rig_steps = [
        _step('hoyoverse.fix_light_direction', 'Fix Light Direction', 'LIGHT_SUN'),
        _step('hoyoverse.apply_hair_clothes_physics', 'Apply Hair & Clothes Physics', 'PHYSICS'),
        _step('hoyoverse.rootshape_filepath_setter', 'Set RootShape Filepath', 'FILE_BLEND', 'INVOKE_DEFAULT'),
    ]
    head_driver_map = {
        GameType.ZENLESS_ZONE_ZERO.name: 'zenless_zone_zero.setup_head_driver',
        GameType.WUTHERING_WAVES.name: 'wuthering_waves.setup_head_driver',
        GameType.SILVER_PALACE.name: 'silver_palace.setup_head_driver',
    }
    rig_steps.append(_step(head_driver_map.get(game_id, 'genshin.setup_head_driver'), 'Set Up Head Driver', 'DRIVER'))

    face_rig_map = {
        GameType.ARKNIGHTS_ENDFIELD.name: [_step('arknights_endfield.setup_face_rig', 'Set Up Isaac Face Rig', 'FACE_MAPS')],
        GameType.PUNISHING_GRAY_RAVEN.name: [_step('punishing_gray_raven.setup_face_rig', 'Set Up Face Rig', 'FACE_MAPS')],
        GameType.HONKAI_IMPACT_3RD.name: [_step('honkai_impact_3rd.setup_face_rig', 'Set Up Face Rig', 'FACE_MAPS')],
        GameType.HONKAI_NEXUS_ANIMA.name: [_step('honkai_nexus_anima.setup_face_rig', 'Set Up Face Rig', 'FACE_MAPS')],
        GameType.WUTHERING_WAVES.name: [
            _step('wuthering_waves.create_face_panel', 'Create Face Panel', 'FACE_MAPS'),
            _step('wuthering_waves.import_face_panel', 'Import Face Panel', 'IMPORT', 'INVOKE_DEFAULT'),
        ],
    }
    rig_steps.extend(face_rig_map.get(game_id, []))
    groups.append(("Rigging, Face & Physics", rig_steps))

    post_steps = [
        _step('genshin.set_color_management_to_standard', 'Set Color Management to Standard', 'COLOR'),
        _step('hoyoverse.rename_shader_materials', 'Rename Shader Materials', 'SORTALPHA'),
        _step('genshin.delete_specific_objects', 'Delete Specific Objects', 'TRASH'),
    ]
    compositor_map = {
        GameType.GENSHIN_IMPACT.name: [
            _step('hoyoverse.custom_composite_node_setup', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
            _step('hoyoverse.post_processing_default_settings', 'Set HYV-PP Defaults', 'FILE_REFRESH'),
        ],
        GameType.MILASTRA_WONDERLAND.name: [
            _step('hoyoverse.custom_composite_node_setup', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
            _step('hoyoverse.post_processing_default_settings', 'Set HYV-PP Defaults', 'FILE_REFRESH'),
        ],
        GameType.HONKAI_STAR_RAIL.name: [
            _step('hoyoverse.custom_composite_node_setup', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
        ],
        GameType.WUTHERING_WAVES.name: [
            _step('wuthering_waves.setup_compositor_nodes', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
        ],
        GameType.NEVERNESS_TO_EVERNESS.name: [
            _step('neverness_to_everness.setup_compositor_nodes', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
        ],
        GameType.ARKNIGHTS_ENDFIELD.name: [
            _step('arknights_endfield.setup_compositor_nodes', 'Setup Compositor Nodes', 'NODE_COMPOSITING'),
        ],
    }
    post_steps.extend(compositor_map.get(game_id, []))
    if game_id == GameType.ZENLESS_ZONE_ZERO.name:
        post_steps.extend([
            _step('zenless_zone_zero.rename_collection_and_rig', 'Rename Collection & Rig', 'OUTLINER_COLLECTION'),
            _step('zenless_zone_zero.move_lighting_panel_to_char_collection', 'Move Lighting Panel to Collection', 'LIGHT'),
        ])
    groups.append(("Post-Processing & Cleanup", post_steps))
    return groups


def get_manual_steps_for_game(game_id: str) -> dict:
    """Return declarative Basic and Advanced manual steps for a built-in or extension game."""
    basic_map = _manual_basic_steps_map()
    if game_id in basic_map:
        return {
            "game_id": game_id,
            "basic": list(basic_map[game_id]),
            "advanced": _manual_advanced_groups(game_id),
        }

    from setup_wizard.api.registries import get_registry_hub
    gdef = get_registry_hub().games.get(game_id)
    if gdef is not None and not gdef.show_manual_setup:
        return {"game_id": game_id, "basic": [], "advanced": []}

    if gdef is not None and gdef.manual_steps is not None:
        basic = [
            _step(
                s.operator,
                s.text,
                s.icon,
                s.operator_context,
                **dict(s.kwargs),
            )
            for s in gdef.manual_steps
        ]
        return {"game_id": game_id, "basic": basic, "advanced": []}

    basic = []
    if gdef and gdef.wizard_operator:
        basic.append(_step(gdef.wizard_operator, 'Setup Character', 'PLAY', game_type=game_id))
    basic.extend([
        _step('genshin.import_materials', 'Import Materials', 'IMPORT', game_type=game_id, setup_mode='ADVANCED'),
        _step('genshin.replace_default_materials', 'Replace Default Materials', 'MATERIAL', game_type=game_id, setup_mode='ADVANCED'),
        _step('genshin.import_textures', 'Import Character Textures', 'TEXTURE', 'INVOKE_DEFAULT', game_type=game_id, setup_mode='ADVANCED'),
        _RIG_STEP,
    ])
    return {
        "game_id": game_id,
        "basic": basic,
        "advanced": _manual_advanced_groups(game_id),
    }


def _draw_manual_step(layout, step, game_id: str):
    from setup_wizard.ui.gi_ui_setup_wizard_menu import OperatorFactory
    if step == _RIG_STEP:
        OperatorFactory.create_rig_character_ui(layout, game_type=game_id)
        return
    col = layout.column(align=True)
    col.operator_context = step.get("operator_context", "EXEC_DEFAULT")
    op_item = col.operator(
        step["operator"],
        text=step["text"],
        icon=step.get("icon", "NONE"),
    )
    if op_item is not None:
        for key, value in step.get("kwargs", {}).items():
            if hasattr(op_item, key):
                setattr(op_item, key, value)


class CSW_PT_Extension_Tools_UI_Layout(Panel):
    bl_label = "Extensions"
    bl_idname = 'CSW_PT_Extension_Tools_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_order = 3

    @classmethod
    def poll(cls, context):
        from setup_wizard.api.registries import get_registry_hub
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        return bool(get_registry_hub().ui_slots_for("between_utilities_and_manual", selected_game))

    def draw(self, context):
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        draw_extension_ui_slots(
            self.layout,
            context,
            "between_utilities_and_manual",
            game_id=selected_game,
        )


class CSW_PT_Old_Setup_UI_Layout(Panel):
    bl_label = "Manual"
    bl_idname = 'CSW_PT_Old_Setup_UI_Layout'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_order = 4
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        spec = get_manual_steps_for_game(selected_game)
        return bool(spec["basic"] or spec["advanced"])

    def draw(self, context):
        pass


class CSW_PT_Manual_Basic_Steps(Panel):
    bl_label = "Basic Steps"
    bl_idname = 'CSW_PT_Manual_Basic_Steps'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_parent_id = 'CSW_PT_Old_Setup_UI_Layout'
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        return bool(get_manual_steps_for_game(selected_game)["basic"])

    def draw(self, context):
        layout = self.layout
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        spec = get_manual_steps_for_game(selected_game)
        box = layout.box()
        for step in spec["basic"]:
            _draw_manual_step(box, step, selected_game)


class CSW_PT_Manual_Advanced_Steps(Panel):
    bl_label = "Advanced Steps"
    bl_idname = 'CSW_PT_Manual_Advanced_Steps'
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gacha Setup"
    bl_parent_id = 'CSW_PT_Old_Setup_UI_Layout'
    bl_order = 2
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        return bool(get_manual_steps_for_game(selected_game)["advanced"])

    def draw(self, context):
        layout = self.layout
        selected_game = getattr(context.scene, 'game_type_dropdown', GameType.GENSHIN_IMPACT.name)
        spec = get_manual_steps_for_game(selected_game)
        for group_label, steps in spec["advanced"]:
            box = layout.box()
            box.label(text=group_label)
            for step in steps:
                _draw_manual_step(box, step, selected_game)

