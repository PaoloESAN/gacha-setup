# Author: michael-gh1
# Originally contributed by Zekium and Modder4869 from Discord

import bpy

# ImportHelper is a helper class, defines filename and
# invoke() function which calls the file selector.
from bpy_extras.io_utils import ImportHelper
from bpy.props import StringProperty
from bpy.types import Operator
from setup_wizard.materials.texture_import_setup.material_default_value_setters import MaterialDefaultValueSetterFactory

from setup_wizard.setup_wizard_operator_base_classes import CustomOperatorProperties
from setup_wizard.materials.texture_import_setup.game_texture_importers import GameTextureImporter, GameTextureImporterFactory
from setup_wizard.materials.texture_import_setup.texture_importer_service import TextureImporterService


class GI_OT_GenshinImportTextures(Operator, ImportHelper, CustomOperatorProperties):
    """Select the folder with the model's textures to import"""
    bl_idname = "genshin.import_textures"  # important since its how we chain file dialogs
    bl_label = "Select Character Folder"

    # ImportHelper mixin class uses this
    filename_ext = "*.*"
    
    import_path: StringProperty(
        name = "Path",
        description = "Path to the folder containing the files to import",
        default = "",
        subtype = 'DIR_PATH'
        )

    filter_glob: StringProperty(
        default="*.*",
        options={'HIDDEN'},
        maxlen=255,  # Max internal buffer length, longer would be clamped.
    )

    def execute(self, context):
        import os
        from setup_wizard.import_order import CHARACTER_MODEL_FOLDER_FILE_PATH, cache_using_cache_key, get_cache

        if not self.file_directory:
            fp = self.filepath or getattr(self, 'import_path', '') or getattr(self, 'directory', '')
            if fp:
                folder = fp if os.path.isdir(fp) else os.path.dirname(fp)
                if folder and os.path.isdir(folder):
                    self.file_directory = folder

        from setup_wizard.domain.game_types import GameType
        if self.file_directory and context.window_manager.cache_enabled:
            cache_using_cache_key(get_cache(context.window_manager.cache_enabled), CHARACTER_MODEL_FOLDER_FILE_PATH, self.file_directory)


        from setup_wizard.utils.texture_utils import fix_missing_textures
        if self.file_directory:
            fix_missing_textures(self.file_directory)

        game_texture_importer: GameTextureImporter = \
            GameTextureImporterFactory.create(self.game_type, self, context)
        material_default_value_setter = MaterialDefaultValueSetterFactory.create(self.game_type)

        texture_importer_service = TextureImporterService(game_texture_importer, material_default_value_setter)
        status = texture_importer_service.import_textures()

        if status == {'FINISHED'}:
            try:
                from setup_wizard.core.user_store import UserConfigStore
                from setup_wizard.materials.scope import (
                    apply_extension_texture_resolvers,
                    resolve_active_character_scope,
                )

                shader_id = UserConfigStore().get_preferred_shader(self.game_type) or ""
                scope = resolve_active_character_scope(context)
                apply_extension_texture_resolvers(
                    self.game_type,
                    shader_id,
                    scope,
                    character_dir=self.file_directory or "",
                )
            except Exception as exc:
                print(f"[SETUP WIZARD] Notice applying extension texture resolvers ({self.game_type}): {exc}")

            texture_importer_service.set_default_values()

        # Enforce persisted locked user shader defaults strictly on the active character's scope
        try:
            from setup_wizard.core.user_store import UserConfigStore
            from setup_wizard.materials.scope import finalize_character_shader_defaults

            shader_id = UserConfigStore().get_preferred_shader(self.game_type) or ""
            finalize_character_shader_defaults(
                self.game_type,
                shader_id,
                context,
                isolate=False,
                locked_only=True,
            )
        except Exception:
            pass

        if self.file_directory:
            fix_missing_textures(self.file_directory)

        super().clear_custom_properties()
        return {'FINISHED'}



register, unregister = bpy.utils.register_classes_factory([GI_OT_GenshinImportTextures])
