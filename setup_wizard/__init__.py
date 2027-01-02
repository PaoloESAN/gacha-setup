import os

bl_info = {
    "name": "Gacha Setup",
    "author": "Mken, OctavoPE, Enthralpy, Zutomi",
    "version": (4, 0, 1),
    "blender": (4, 1, 0),
    "location": "3D View > Sidebar > Gacha Setup",
    "description": "An addon to streamline the character model setup process for Gacha games in Blender 4.1+",
    "warning": "",
    "doc_url": "https://gacha-setup.pages.dev/",
    "support": "COMMUNITY",
    "category": "Anime",
    "license": "GPL-3.0-or-later",
    "tracker_url": "",
}

# Blender 4.2+/5.x deletes `mod.bl_info` on extension packages (`bl_ext.*`) right
# before calling `register()`. Keep a separate copy so internal code never hits
# `NameError: name 'bl_info' is not defined` when installed as a Blender Extension.
ADDON_INFO = dict(bl_info)


def get_addon_info():
    """Return addon metadata dict even after Blender strips `bl_info` on extensions."""
    return ADDON_INFO

is_test_env = (
    os.environ.get("PYTEST_VERSION") is not None
)  # This environ variable gets set when pytest is run

if is_test_env:
    pytest_version = os.environ.get("PYTEST_VERSION")
    print(f"Pytest version: {pytest_version}")
else:
    import importlib
    import os
    import sys

    import bpy

    # Clear cached submodules and invalidate importlib's directory caches when
    # Blender overwrites/reloads the addon in place (e.g. drag-and-drop .zip),
    # otherwise Python's stale FileFinder cache can raise "No module named
    # 'setup_wizard.operators'" right after the folder is replaced on disk.
    _pkg_dir = os.path.dirname(os.path.abspath(__file__))
    _pkg_parent = os.path.dirname(_pkg_dir)
    if _pkg_parent not in sys.path:
        sys.path.insert(0, _pkg_parent)
    if __name__ in sys.modules:
        sys.modules[__name__].__path__ = [_pkg_dir]
        if __name__ != "setup_wizard":
            sys.modules["setup_wizard"] = sys.modules[__name__]

    _pkg_prefixes = (f"{__name__}.", "setup_wizard.")
    for _mod_name in [
        name for name in list(sys.modules)
        if name.startswith(_pkg_prefixes)
    ]:
        sys.modules.pop(_mod_name, None)
    importlib.invalidate_caches()

    import setup_wizard.addon_updater.addon_updater_ops as addon_updater_ops
    import setup_wizard.operators.genshin_setup_wizard
    import setup_wizard.services.isolation
    import setup_wizard.ui.addon_icon_manager as addon_icon_manager
    import setup_wizard.ui.gi_ui_setup_wizard_menu
    from setup_wizard.operators.sp_operations import (
        SP_OT_SilverPalaceSetupWizardUI,
        SP_OT_SetUpCharacter,
        SP_OT_SetUpMaterials,
        SP_OT_SetUpOutlines,
        SP_OT_SetUpHeadDriver,
        SP_OT_FinishSetup,
        SP_OT_CreateShapekeyPanel,
    )
    from setup_wizard.ui.sp_character_settings import (
        SP_OT_ResetCharacterSettings,
        SP_OT_TimePreset,
        SP_OT_UpdateShadows,
        SP_OT_AddBlush,
        SP_OT_UpdateEyes,
        SP_PT_CharacterSettings,
        register as register_sp_properties,
        unregister as unregister_sp_properties,
    )
    from setup_wizard.character_rig_setup.character_rigger_operator import (
        GI_OT_RigCharacter,
        GI_OT_CharacterRiggerOperator,
        GI_OT_ApplyHairClothesPhysicsOperator,
        GI_OT_ApplyHairDressPhysicsOperator,
        ZZZ_OT_FixBoneChains,
    )
    from setup_wizard.character_rig_setup.wuwa_face_panel import (
        WW_OT_CreateFacePanel,
        WW_OT_ImportFacePanel,
    )
    from setup_wizard.character_rig_setup.ake_face_rig import (
        AKE_OT_SetUpIsaacFaceRig,
        AKE_OT_CreateShapekeyPanel,
    )
    from setup_wizard.character_rig_setup.hsr_face_rig import (
        HSR_OT_CreateShapekeyPanel,
    )
    from setup_wizard.character_rig_setup.nte_face_rig import (
        NTE_OT_CreateShapekeyPanel,
    )
    from setup_wizard.character_rig_setup.character_rigger_props import (
        CharacterRiggerPropertyGroup,
        CharacterRiggerPropertyManager,
    )
    from setup_wizard.operators.genshin_compositing_node_setup import (
        GI_OT_PostProcessingCompositingSetup,
    )
    from setup_wizard.ui.compositor_setup import (
        GACHA_OT_RunCompositing,
        GACHA_PT_CompositorSetup,
        GACHA_PT_CompositorBasicSetup,
    )
    from setup_wizard.operators.genshin_import_character_model import (
        GI_OT_SetUpCharacter,
        HSR_OT_SetUpCharacter,
        ZZZ_OT_SetUpCharacter,
        NTE_OT_SetUpCharacter,
        WW_OT_SetUpCharacter,
        AKE_OT_SetUpCharacter,
        PGR_OT_SetUpCharacter,
        HI3_OT_SetUpCharacter,
        HNA_OT_SetUpCharacter,
        GI_OT_ClearPose,
        GI_OT_ReorientBones,
    )
    from setup_wizard.operators.genshin_import_materials import (
        GI_OT_SetUpMaterials,
        HSR_OT_SetUpMaterials,
        ZZZ_OT_SetUpMaterials,
        NTE_OT_SetUpMaterials,
        NTE_OT_SetUpOutlines,
        NTE_OT_SetUpHairSpecular,
        WW_OT_SetUpMaterials,
        AKE_OT_SetUpMaterials,
        AKE_OT_SetUpOutlines,
        PGR_OT_SetUpMaterials,
        HI3_OT_SetUpMaterials,
        HNA_OT_SetUpMaterials,
    )

    from setup_wizard.operators.genshin_import_outlines import (
        GI_OT_SetUpOutlines,
        HSR_OT_SetUpOutlines,
        ZZZ_OT_SetUpOutlines,
        WW_OT_SetUpOutlines,
        PGR_OT_SetUpOutlines,
        HI3_OT_SetUpOutlines,
        HNA_OT_SetUpOutlines,
    )
    from setup_wizard.operators.genshin_animate_mode import GI_OT_ToggleAnimateMode
    from setup_wizard.operators.genshin_setup_wizard import (
        GI_OT_GenshinSetupWizardUI,
        HSR_OT_HonkaiStarRailSetupWizardUI,
        PGR_OT_SetupWizardUI,
        HI3_OT_SetupWizardUI,
        HNA_OT_SetupWizardUI,
        ZZZ_OT_SetupWizardUI,
        NTE_OT_SetupWizardUI,
        WW_OT_WutheringWavesSetupWizardUI,
        AKE_OT_ArknightsEndfieldSetupWizardUI,
        setup_dependencies,
    )
    from setup_wizard.operators.genshin_setup_wizard import (
        register as register_genshin_setup_wizard,
    )
    from setup_wizard.milastra import MILASTRA_OT_SetupWizardUI
    from setup_wizard.operators.set_up_head_driver import (
        ZZZ_OT_SetUpHeadDriver,
        WW_OT_SetUpHeadDriver,
        AKE_OT_SetUpHeadDriver,
    )
    from setup_wizard.operators.misc_operations import (
        HNA_OT_ApplyMaterialSettings,
        HYV_OT_FixLightDirection,
        ZZZ_OT_RenameCollectionAndRig,
        ZZZ_OT_MoveLightingPanelToCharacterCollection,
        ZZZ_OT_SetupBloom,
    )
    from setup_wizard.services.zzz_outline_mask_service import ZZZ_OT_CreateFaceOutlineMask
    from setup_wizard.operators.misc_final_steps import (
        GI_OT_FixTransformations,
        GI_OT_FinishSetup,
        HSR_OT_FinishSetup,
        ZZZ_OT_FinishSetup,
        NTE_OT_FinishSetup,
        NTE_OT_SetupCompositorNodes,
        WW_OT_FinishSetup,
        WW_OT_SetupCompositorNodes,
        AKE_OT_FinishSetup,
        AKE_OT_SetupCompositorNodes,
        PGR_OT_FinishSetup,
        HI3_OT_FinishSetup,
        HNA_OT_FinishSetup,
    )
    from setup_wizard.character_rig_setup.pgr_face_rig import PGR_OT_SetupFaceRig
    from setup_wizard.character_rig_setup.hi3_face_rig import HI3_OT_SetupFaceRig
    from setup_wizard.character_rig_setup.hna_face_rig import HNA_OT_SetupFaceRig
    from setup_wizard.ui.ake_ui_setup_wizard_menu import (
        AKE_PT_Rig_Character_Settings,
        register_ake_properties,
        unregister_ake_properties,
        ake_frame_change_handler,
    )
    from setup_wizard.operators.wuwa_operations import (
        WW_OT_ToggleAnimateMode,
        WW_OT_ToggleOutlines,
        WW_OT_ToggleHairTrans,
        WW_OT_ToggleStarMotion,
        WW_OT_ToggleAlphaTransparency,
        WW_OT_FixEyeUV,
        WW_OT_SeparateMesh,
        WW_OT_SetPerformanceMode,
        WW_OT_SetQualityMode,
        register_wuwa_properties,
        unregister_wuwa_properties,
        wuwa_frame_change_handler,
    )
    from setup_wizard.preferences import CharacterSetupWizardAddonPreferences
    from setup_wizard.ui.gi_ui_setup_wizard_menu import (
        GI_PT_Rig_Character_Settings,
        GI_OT_SetupLightingPanel,
        GI_OT_SelectLightingPanel,
        GI_OT_ToggleLightingPanelVisibility,
        register_gi_properties,
        unregister_gi_properties,
        UI_Properties,
    )
    from setup_wizard.ui.hsr_ui_setup_wizard_menu import (
        HSR_PT_Rig_Character_Settings,
        register_hsr_properties,
        unregister_hsr_properties,
    )
    from setup_wizard.ui.nte_ui_setup_wizard_menu import (
        NTE_PT_Rig_Character_Settings,
    )
    from setup_wizard.ui.wuwa_ui_setup_wizard_menu import (
        WW_PT_Rig_Character_Settings,
    )
    from setup_wizard.ui.unified_ui_setup_wizard_menu import (
        CSW_PT_Updates_Popover,
        CSW_PT_Updater_UI_Layout,
        CSW_PT_Unified_Character_Setup_Wizard_UI_Layout,
        CSW_PT_Extension_Tools_UI_Layout,
        CSW_PT_Old_Setup_UI_Layout,
        CSW_PT_Manual_Basic_Steps,
        CSW_PT_Manual_Advanced_Steps,
        CSW_OT_SelectGame,
        CSW_MT_GameSelectorMenu,
    )
    from setup_wizard.utilities.ui import CSW_PT_Utilities_UI_Layout, CSW_OT_JideehCamera
    from setup_wizard.utilities.vmd_motion import CSW_OT_ApplyVMD
    from setup_wizard.utilities.jideeh_cam_rig import CSW_OT_CreateCameraPro, CSW_OT_CreateJideehCamrig
    from setup_wizard.utilities.eye_through_hair import CSW_OT_EyeThroughHair
    from setup_wizard.utilities.hair_shadows import CSW_OT_HairShadows

    from setup_wizard.ui.zzz_ui_setup_wizard_menu import (
        ZZZ_PT_Rig_Character_Settings,
        ZZZ_OT_SelectLightingPanel,
        ZZZ_OT_ToggleLightingPanelVisibility,
        register_zzz_properties,
        unregister_zzz_properties,
    )
    from setup_wizard.ui.pgr_character_settings import (
        PGR_PT_CharacterSettings,
        PGR_OT_CharacterLightingPreset,
    )
    from setup_wizard.ui.hi3_character_settings import (
        HI3_PT_CharacterSettings,
        HI3_OT_CharacterLightingPreset,
        register_hi3_properties,
        unregister_hi3_properties,
    )
    from setup_wizard.ui.hna_character_settings import (
        HNA_PT_CharacterSettings,
        register_hna_properties,
        unregister_hna_properties,
    )

    setup_dependencies()

    classes = [
        HNA_PT_CharacterSettings,
        HNA_OT_ApplyMaterialSettings,
        CharacterRiggerPropertyGroup,
        CharacterRiggerPropertyManager,
        CharacterSetupWizardAddonPreferences,
        CSW_PT_Updates_Popover,
        CSW_PT_Updater_UI_Layout,
        CSW_OT_SelectGame,
        CSW_MT_GameSelectorMenu,
        CSW_PT_Unified_Character_Setup_Wizard_UI_Layout,
        CSW_PT_Utilities_UI_Layout,
        CSW_OT_JideehCamera,
        CSW_OT_ApplyVMD,
        CSW_OT_CreateCameraPro,
        CSW_OT_CreateJideehCamrig,
        CSW_OT_EyeThroughHair,
        CSW_OT_HairShadows,
        CSW_PT_Extension_Tools_UI_Layout,
        CSW_PT_Old_Setup_UI_Layout,
        CSW_PT_Manual_Basic_Steps,
        CSW_PT_Manual_Advanced_Steps,
        GI_PT_Rig_Character_Settings,
        GI_OT_SetupLightingPanel,
        GI_OT_SelectLightingPanel,
        GI_OT_ToggleLightingPanelVisibility,
        GACHA_OT_RunCompositing,
        GACHA_PT_CompositorSetup,
        GACHA_PT_CompositorBasicSetup,
        GI_OT_GenshinSetupWizardUI,
        GI_OT_SetUpCharacter,
        GI_OT_ClearPose,
        GI_OT_ReorientBones,
        GI_OT_SetUpMaterials,
        GI_OT_SetUpOutlines,
        GI_OT_ToggleAnimateMode,
        GI_OT_FixTransformations,
        GI_OT_FinishSetup,
        GI_OT_RigCharacter,
        GI_OT_CharacterRiggerOperator,
        GI_OT_ApplyHairClothesPhysicsOperator,
        GI_OT_ApplyHairDressPhysicsOperator,
        GI_OT_PostProcessingCompositingSetup,
        HSR_PT_Rig_Character_Settings,
        HSR_OT_HonkaiStarRailSetupWizardUI,
        HSR_OT_SetUpCharacter,
        HSR_OT_SetUpMaterials,
        HSR_OT_SetUpOutlines,
        HSR_OT_FinishSetup,
        # Punishing: Gray Raven
        PGR_PT_CharacterSettings,
        PGR_OT_CharacterLightingPreset,
        PGR_OT_SetupWizardUI,
        PGR_OT_SetUpCharacter,
        PGR_OT_SetUpMaterials,
        PGR_OT_SetUpOutlines,
        # Honkai Impact 3rd
        HI3_PT_CharacterSettings,
        HI3_OT_CharacterLightingPreset,
        HI3_OT_SetupWizardUI,
        HI3_OT_SetUpCharacter,
        HI3_OT_SetUpMaterials,
        HI3_OT_SetUpOutlines,
        # Honkai: Nexus Anima
        HNA_OT_SetupWizardUI,
        HNA_OT_SetUpCharacter,
        HNA_OT_SetUpMaterials,
        HNA_OT_SetUpOutlines,
        ZZZ_PT_Rig_Character_Settings,
        ZZZ_OT_SetupWizardUI,
        ZZZ_OT_SetUpCharacter,
        ZZZ_OT_SetUpMaterials,
        ZZZ_OT_SetUpOutlines,
        ZZZ_OT_FinishSetup,
        ZZZ_OT_FixBoneChains,
        ZZZ_OT_SetUpHeadDriver,
        ZZZ_OT_RenameCollectionAndRig,
        ZZZ_OT_MoveLightingPanelToCharacterCollection,
        ZZZ_OT_SetupBloom,
        HYV_OT_FixLightDirection,
        ZZZ_OT_CreateFaceOutlineMask,
        ZZZ_OT_SelectLightingPanel,
        ZZZ_OT_ToggleLightingPanelVisibility,
        NTE_PT_Rig_Character_Settings,
        NTE_OT_SetupWizardUI,
        NTE_OT_SetUpCharacter,
        NTE_OT_SetUpMaterials,
        NTE_OT_SetUpOutlines,
        NTE_OT_SetUpHairSpecular,
        NTE_OT_SetupCompositorNodes,
        NTE_OT_FinishSetup,
        # Wuthering Waves (Gustling Waters)
        WW_PT_Rig_Character_Settings,
        WW_OT_WutheringWavesSetupWizardUI,
        WW_OT_SetUpCharacter,
        WW_OT_SetUpMaterials,
        WW_OT_SetUpOutlines,
        WW_OT_SetUpHeadDriver,
        WW_OT_FinishSetup,
        WW_OT_SetupCompositorNodes,
        WW_OT_CreateFacePanel,
        WW_OT_ImportFacePanel,
        WW_OT_ToggleAnimateMode,
        WW_OT_ToggleOutlines,
        WW_OT_ToggleHairTrans,
        WW_OT_ToggleStarMotion,
        WW_OT_ToggleAlphaTransparency,
        WW_OT_FixEyeUV,
        WW_OT_SeparateMesh,
        WW_OT_SetPerformanceMode,
        WW_OT_SetQualityMode,
        # Arknights: Endfield
        AKE_PT_Rig_Character_Settings,
        AKE_OT_ArknightsEndfieldSetupWizardUI,
        AKE_OT_SetUpCharacter,
        AKE_OT_SetUpMaterials,
        AKE_OT_SetUpOutlines,
        AKE_OT_FinishSetup,
        AKE_OT_SetupCompositorNodes,
        AKE_OT_SetUpIsaacFaceRig,
        AKE_OT_CreateShapekeyPanel,
        HSR_OT_CreateShapekeyPanel,
        NTE_OT_CreateShapekeyPanel,
        PGR_OT_FinishSetup,
        HI3_OT_FinishSetup,
        HNA_OT_FinishSetup,
        PGR_OT_SetupFaceRig,
        HI3_OT_SetupFaceRig,
        HNA_OT_SetupFaceRig,
        MILASTRA_OT_SetupWizardUI,
        SP_OT_SilverPalaceSetupWizardUI,
        SP_OT_SetUpCharacter,
        SP_OT_SetUpMaterials,
        SP_OT_SetUpOutlines,
        SP_OT_SetUpHeadDriver,
        SP_OT_FinishSetup,
        SP_OT_CreateShapekeyPanel,
        SP_OT_ResetCharacterSettings,
        SP_OT_TimePreset,
        SP_OT_UpdateShadows,
        SP_OT_AddBlush,
        SP_OT_UpdateEyes,
        SP_PT_CharacterSettings,
    ]

    def _apply_default_game_pref():
        try:
            from setup_wizard.api.registries import get_registry_hub
            from setup_wizard.core.user_store import UserConfigStore
            scene = getattr(bpy.context, "scene", None)
            if scene is None or not hasattr(scene, "game_type_dropdown"):
                return None
            prefs = UserConfigStore().load_general_prefs()
            target = prefs.default_game_id
            hub = get_registry_hub()
            if target and target in hub.games and not bpy.data.filepath and not scene.get("_gacha_user_selected_game"):
                scene.game_type_dropdown = target
        except Exception:
            pass
        return None

    def _gacha_prewarm():
        """Warm lookup caches without changing the saved scene's shaders.

        Compatibility patches run during material setup. Rebuilding shader
        groups here also runs after load_post and can overwrite authored rim
        lighting inside Global Material Properties when reopening a file.
        """
        try:
            from setup_wizard.ui.character_settings_utils import invalidate_caches
            invalidate_caches()
            from setup_wizard.ui.character_settings_tabs import hide_registered_rig_layers
            hide_registered_rig_layers()
            _apply_default_game_pref()
        except Exception:
            pass
        return None

    @bpy.app.handlers.persistent
    def gacha_rig_ui_load_post_handler(dummy=None):
        try:
            bpy.app.timers.register(_gacha_prewarm, first_interval=0.5)
        except Exception:
            pass

    _EXTENSION_LOADER = None

    def register():
        global _EXTENSION_LOADER
        sys.modules.setdefault("setup_wizard", sys.modules[__name__])
        try:
            from setup_wizard.core.builtins import register_builtin_definitions
            register_builtin_definitions()
        except Exception as e:
            print(f"[GACHA SETUP] Notice registering built-in definitions: {e}")
        try:
            from setup_wizard.importing.handlers import register_builtin_format_handlers
            register_builtin_format_handlers()
        except Exception as e:
            print(f"[GACHA SETUP] Notice registering built-in format handlers: {e}")
        try:
            from setup_wizard.extensions.loader import ExtensionLoader
            _EXTENSION_LOADER = ExtensionLoader()
            for status in _EXTENSION_LOADER.load_all():
                if not status.loaded:
                    print(f"[GACHA SETUP] Extension '{status.extension_id}' failed to load: {status.error}")
        except Exception as e:
            print(f"[GACHA SETUP] Notice loading local extensions: {e}")
        UI_Properties.create_custom_ui_properties()
        from setup_wizard.ui.character_library import register as register_character_library
        register_character_library()
        from setup_wizard.ui.character_settings_tabs import register as register_character_tabs
        register_character_tabs()
        from setup_wizard.ui import global_settings as _global_settings
        _global_settings.register()
        from setup_wizard.ui.settings_engine import panel as _ext_settings_panel
        _ext_settings_panel.register()
        try:
            register_genshin_setup_wizard()
        except Exception:
            pass
        for cls in classes:
            if getattr(cls, "is_registered", False):
                continue
            try:
                bpy.utils.register_class(cls)
            except ValueError:
                pass
            except Exception as e:
                print(f"[GACHA SETUP] Notice registering {cls}: {e}")
        for cls_name in dir(bpy.types):
            if cls_name.startswith("VIEW3D_PT_"):
                cls_prop = getattr(bpy.types, cls_name, None)
                if cls_prop and getattr(cls_prop, "bl_category", "") == "Item" and getattr(cls_prop, "bl_label", "") in ["Properties", "Context Properties"]:
                    try:
                        bpy.utils.unregister_class(cls_prop)
                        cls_prop.bl_order = 4
                        cls_prop.bl_options = {'DEFAULT_CLOSED'}
                        bpy.utils.register_class(cls_prop)
                    except Exception:
                        pass
        from setup_wizard.character_rig_setup.lighting_panel_setup import register_fresnel_repair
        register_fresnel_repair()
        from setup_wizard.utils.genshin_engine_nodes import register as register_genshin_engine_nodes
        register_genshin_engine_nodes()
        from setup_wizard.utilities.new_lights import register as register_new_lights
        register_new_lights()
        register_wuwa_properties()
        register_zzz_properties()
        register_hsr_properties()
        register_gi_properties()
        register_ake_properties()
        register_hi3_properties()
        from setup_wizard.ui.pgr_character_settings import register_pgr_properties
        register_pgr_properties()
        from setup_wizard.ui.nte_character_settings import register_nte_properties
        register_nte_properties()
        register_hna_properties()
        register_sp_properties()
        from setup_wizard.materials.gacha_base_toon import register_gbt_ui
        register_gbt_ui()
        setup_wizard.services.isolation.register()
        bpy.app.handlers.render_init[:] = [
            h for h in bpy.app.handlers.render_init
            if getattr(h, "__name__", None) not in {
                wuwa_frame_change_handler.__name__,
                ake_frame_change_handler.__name__,
            }
        ]
        bpy.app.handlers.render_init.append(wuwa_frame_change_handler)
        # Genshin controls write through their property update callbacks.
        # Rendering must preserve values and links authored in shader nodes.
        bpy.app.handlers.render_init.append(ake_frame_change_handler)
        bpy.app.handlers.load_post[:] = [
            h for h in bpy.app.handlers.load_post
            if getattr(h, "__name__", None) != gacha_rig_ui_load_post_handler.__name__
        ]
        bpy.app.handlers.load_post.append(gacha_rig_ui_load_post_handler)
        try:
            bpy.app.timers.register(_apply_default_game_pref, first_interval=0.0)
        except Exception:
            pass
        try:
            bpy.app.timers.register(_gacha_prewarm, first_interval=1.0)
        except Exception:
            pass
        addon_icon_manager.register_icons()
        addon_updater_ops.register(ADDON_INFO)
        try:
            from setup_wizard.sp_shader import rescue as _sp_rescue
            _sp_rescue.register()
        except Exception as e:
            print(f"[GACHA SETUP] SP rescue register notice: {e}")
        try:
            from setup_wizard.api.events import mark_ready as _mark_api_ready
            _mark_api_ready()
        except Exception as e:
            print(f"[GACHA SETUP] API ready signal notice: {e}")


    def unregister():
        try:
            from setup_wizard.api.events import mark_not_ready as _mark_api_not_ready
            _mark_api_not_ready()
        except Exception:
            pass
        global _EXTENSION_LOADER
        if _EXTENSION_LOADER is not None:
            try:
                _EXTENSION_LOADER.unload_all()
            except Exception:
                pass
            _EXTENSION_LOADER = None
        from setup_wizard.ui.character_library import unregister as unregister_character_library
        unregister_character_library()
        from setup_wizard.ui.character_settings_tabs import unregister as unregister_character_tabs
        unregister_character_tabs()
        from setup_wizard.ui import global_settings as _global_settings
        _global_settings.unregister()
        from setup_wizard.ui.settings_engine import panel as _ext_settings_panel
        _ext_settings_panel.unregister()
        from setup_wizard.utilities.new_lights import unregister as unregister_new_lights
        unregister_new_lights()
        from setup_wizard.character_rig_setup.lighting_panel_setup import unregister_fresnel_repair
        unregister_fresnel_repair()
        from setup_wizard.utils.genshin_engine_nodes import unregister as unregister_genshin_engine_nodes
        unregister_genshin_engine_nodes()
        from setup_wizard.ui.pgr_character_settings import unregister_pgr_properties
        unregister_pgr_properties()
        from setup_wizard.ui.nte_character_settings import unregister_nte_properties
        unregister_nte_properties()
        unregister_hna_properties()
        unregister_sp_properties()
        from setup_wizard.materials.gacha_base_toon import unregister_gbt_ui
        unregister_gbt_ui()
        try:
            from setup_wizard.sp_shader import rescue as _sp_rescue
            _sp_rescue.unregister()
        except Exception:
            pass
        unregister_hi3_properties()
        addon_icon_manager.unregister_icons()
        if gacha_rig_ui_load_post_handler in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(gacha_rig_ui_load_post_handler)
        if wuwa_frame_change_handler in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.remove(wuwa_frame_change_handler)
        if wuwa_frame_change_handler in bpy.app.handlers.render_init:
            bpy.app.handlers.render_init.remove(wuwa_frame_change_handler)
        if ake_frame_change_handler in bpy.app.handlers.frame_change_post:
            bpy.app.handlers.frame_change_post.remove(ake_frame_change_handler)
        if ake_frame_change_handler in bpy.app.handlers.render_init:
            bpy.app.handlers.render_init.remove(ake_frame_change_handler)
        addon_updater_ops.unregister()
        unregister_gi_properties()
        unregister_hsr_properties()
        unregister_zzz_properties()
        unregister_ake_properties()
        unregister_wuwa_properties()
        setup_wizard.services.isolation.unregister()
        try:
            setup_wizard.operators.genshin_setup_wizard.unregister()
        except Exception:
            pass
        for cls in reversed(classes):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
