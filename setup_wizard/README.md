# Gacha Setup for Blender

**Gacha Setup** is a fork of the original Setup Wizard add-on, created to provide a simple, automated character setup process for Gacha models. **Blender 5.2 is recommended**, and the add-on is compatible with **Blender/Goo Engine 4.1+**. When using Blender versions **below 4.5**, install **BetterFBX** to import models.

**Important**: This tool is intended to be used with:
* Festivity's Genshin Impact Shader: https://github.com/festivize/Blender-miHoYo-Shaders
* Festivity's Honkai: Star Rail Shader: https://github.com/festivities/Blender-StellarToon
* Nya222's Honkai: Star Rail Shader (Omatsuri Discord Server)
* Zenless Zone Zero (ZZZ) & Neverness to Everness (NTE) Shaders
* JaredNyts's Gustling Waters Shader for Wuthering Waves (WuWa)

**Compatibility**: Blender 5.2 is recommended; Blender/Goo Engine 4.1+ are also supported. **BetterFBX is required when using Blender below 4.5.**

---

## Additional Add-ons

The following add-on dependencies are bundled in the `dependencies` directory and will be **automatically installed and enabled** if they are not already present in your Blender environment:

* **ExpyKit**: [pKrime/Expy-Kit](https://github.com/pKrime/Expy-Kit) — Installed for automating Rigify character rigging setups.
* **UEFormat**: [h4lfheart/UEFormat](https://github.com/h4lfheart/UEFormat) — Installed for importing Neverness to Everness (NTE) character models.

---

## Features & Modifications

- **Blender 5.x Full Support**:
  - Added support and compatibility fixes for Blender 5.2+.
  - Dynamically queries active armature bone collections for interactive N-panel **Rig Layers UI** (with visibility toggles and solo star $\star$ buttons).
  - Resolved null pointer crashes, updated legacy Python API calls, and cleaned up final setup operations.
- **Honkai: Star Rail (HSR) Rigging & Texture Pipeline**:
  - Integrated complete HSR character rigging and automatic texture loading pipelines.
  - Corrected finger, arm, torso, and hip bone rotations/hierarchies.
  - Implemented advanced eye tracking controls and a dynamic eye Y-location driver system to prevent eye popping and mesh clipping during shape key expressions.
- **Zenless Zone Zero (ZZZ) Model & Rigging Suite**:
  - Added full support for importing and setting up ZZZ models with custom breast/breath physics controls (`Torso (IK)`).
  - Integrated the specialized ZZZ facial rig (v6) with advanced shapekey drivers and eye tracking by jideeh.
  - Corrected shoulder widget roll rotations and repositioned thigh parent controls.
  - Automated character collection/armature renaming and `lights` collection handling with native completion status popups.
- **Neverness to Everness (NTE) Support**:
  - Integrated complete character importing, UEFormat support, material assignment, outline setup, and compositor post-processing node configuration.
- **Shader, Outline & Material Fixes**:
  - Fixed broken outline rendering, eyeshadow, and outline line thickness across Genshin, ZZZ, HSR, and NTE models.
  - Enhanced post-processing execution and automated texture binding for both manual and standard imports.
- **Codebase Refactoring & Streamlining**:
  - Removed Punishing: Gray Raven (PGR) support and stopped bundling older third-party dependencies such as BetterFBX and the legacy auto-updater. BetterFBX must be installed separately when using Blender below 4.5.

---

## Disclaimer & Credits

This project is an unofficial community tool built for Blender. 

- **No Game Assets Included:** This repository does NOT contain, host, or distribute any 3D models, textures, or proprietary files from any game. Users are responsible for importing their own legally acquired assets.
- **Trademarks:** All game titles (*Genshin Impact*, *Honkai: Star Rail*, *Zenless Zone Zero*, *Wuthering Waves*, *Neverness to Everness*), logos, and character names are registered trademarks of their respective owners (miHoYo / HoYoverse, Kuro Games, Hotta Studio, Perfect World Games).
- **Affiliation:** This project is an independent community tool and is not affiliated with, sponsored by, or endorsed by the game publishers or studios mentioned above.

---

## License & Attribution

This project is a derivative work modified in 2026 and distributed under the GNU General Public License v3 (GPL v3).

- **Original Repository & Author**: [michael-gh1/Addons-And-Tools-For-Blender-miHoYo-Shaders](https://github.com/michael-gh1/Addons-And-Tools-For-Blender-miHoYo-Shaders)

### Original Project Credits & Acknowledgments

Thanks to all those who collaborated on the original project:

* [@Festivity](https://github.com/festivities) — [YouTube](https://www.youtube.com/channel/UCXCTHNBA8TVs0s5aQuNtWwg) | [Twitter](https://x.com/festivizing)
* TheyCallMeSpy
* Sultana
* M4urlcl0
* Modder4869
* [@BonnyAnimations](https://github.com/BonnyAnimations) — [YouTube](https://www.youtube.com/@BonnyAnimations) | [Twitter](https://x.com/BonnyTweetsOFF)
* Enthralpy — [YouTube](https://www.youtube.com/@Enthralpy) | [Twitter](https://x.com/Enthralpy)
* [@OctavoPE](https://github.com/OctavoPE) — [Twitter](https://x.com/Llama3D)
* [@nytsjared](https://github.com/nytsjared)
* SubutaiProduction — [YouTube](https://www.youtube.com/@SubutaiProduction) | [Twitter](https://twitter.com/SubutaiEdits)
* Aiko — [YouTube](https://www.youtube.com/@AikoDesu) | [Twitter](https://x.com/Aiko__ya)

### Additional Credits & Acknowledgments (This Project)

* **Genshin Impact**:
  * **Shader**: [Blender-miHoYo-Shaders](https://github.com/festivize/Blender-miHoYo-Shaders) by Festivity
  * **Sandrone Pupil**: VANS
  * **Pupil Highlight**: nedarb183
* **HSR**:
  * **Shader**: [Blender-StellarToon](https://github.com/festivities/Blender-StellarToon) by Festivity
  * **Face Rig**: Isaac / Just_ScaasI
* **ZZZ**:
  * **Shader**: Kytherity, Just_ScaasI, BonnyAnimations, Aiko
  * **Rigging + Scripting**: Enthralpy
  * **Supervised and made possible by**: Stormz67
  * **Face Rig**: [@jideeh](https://github.com/Jideeh1)
    * **Poke / Enthralpy**: Driver Logic
    * **Isaac / Just_ScaasI**: Facerig Logic + Widgets
    * **The_Crabnuts / Kan_Natto**: Facerig Logic + Widgets
* **NTE**:
  * **Shader**: Omatsuri Discord
  * **Rig**: 矩阵映画
* **WuWa / Wuthering Waves**:
  * **Shader**: [Gustling Waters](https://github.com/nytsjared/Gustling-Waters) by [@nytsjared](https://github.com/nytsjared)
  * **Base Addon & Rigging**: [Blender-WuWa-Character-Setup](https://github.com/fnoji/Blender-WuWa-Character-Setup) by [@fnoji](https://github.com/fnoji)
* **Hair & Clothes Physics**:
  * [thewindlead](https://www.youtube.com/@thewindlead)
* **Assets**:
  * **Hiragara**: Character assets
  * **HoyoToon**: Assets · [Discord](https://discord.com/invite/hoyotoon)
* **Logo Icon**: <a href="https://www.flaticon.com/free-icons/star" title="star icons">Star icons created by Magnific - Flaticon</a>
* **[omokazu](https://www.tiktok.com/@omodotkazu)** — Durin & Mitya reviewer · [TikTok](https://www.tiktok.com/@omodotkazu) | [X](https://x.com/omodotkazu)
* **[Dimi sama](https://github.com/Dimi-Sama)** — [GitHub](https://github.com/Dimi-Sama)
